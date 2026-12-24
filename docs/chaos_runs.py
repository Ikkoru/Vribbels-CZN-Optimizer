"""Write `docs/chaos_runs.tsv`: one Chaos run per row, and report what
pays in a run and whether it has moved.

    python docs/chaos_runs.py          # the runs' file, snapshots, and logs since the newest row
    python docs/chaos_runs.py --all    # the same, and every log, loose and archived
    python docs/chaos_runs.py --full   # the report with every row, nothing pooled
    python docs/chaos_runs.py --ship   # and write the newest season's figures into chaos_estimate.SHIPPED
    python docs/chaos_runs.py --out my_runs.tsv    # write the table there instead
    python docs/chaos_runs.py --data "C:\\CZN Optimizer\\snapshots"   # read another data folder

`docs/chaos_runs.cmd` runs the first from Explorer, passing on any of
these. **`docs/chaos_runs.tsv` holds the maintainer's own runs**: anyone
else gives `--out`, or their runs join those. `--data` reads the
folder a built program keeps beside its `.exe` instead of
`Vribbels/snapshots`. `docs/chaos_runs_xlsx.py` turns a table into a
spreadsheet.

**A run comes from three places, and is one row.** The capture files
every Chaos run into a file of its own (`Vribbels/chaos_store.py`);
snapshots from before that file carry theirs as `chaos_runs`; and a
debug log replays through the same capture code to the same records --
see `Addon._note_chaos` in `Vribbels/capture/addon.py`. A run is
keyed by the second it cleared, which all three give alike, so a run
several hold is one row, whose `log` names the debug log.

**A run can span captures**, and the logs replay in order into one
folder, so a run one leaves open is taken up by the next, as the
capture does. What was played while no capture watched -- on another
device, or between two captures -- is in `gaps`: what the clear's own
restatement recovers, placed by the amounts the season's runs were
seen paying, and what stays unknown, which makes the run partial and
leaves it out of the mark rates.

**Only the live season's own Chaos is averaged for what it pays.** A
past season's Chaos -- entered through the Zero System -- pays the live
season's currency too, but less, so the means, the report and the
shipped figures read the season's own Chaos alone, and every other
Chaos gets its own lines after them. **How often a fight carries a mark
is read over every Chaos**: nothing found so far sets one Chaos's rate
apart, and the figures are rebuilt from the rows whenever that changes.
Each mark is counted over the Chaoses it has been met in, so a season's
own mark is not thinned by runs that cannot meet it.

Re-run it after any capture that holds a run. **By default it reads
every loose snapshot, and only the logs from the one that holds the
newest log-read row onward** -- that log is read again, since a run may
have been added to it after the last pass -- and keeps every older row
as the file has it. The archive is opened only when that log is no
longer loose. `--all` rebuilds every row, which is what a change to how
a run is read needs.

**Columns to the RIGHT of `log` are yours and are kept**, matched to
the run by its `date`: what happened in a run that the wire cannot say,
such as a boss lost to.

**`missed` is the one of yours this script reads**, and is always
there to fill in: what a run would have paid but for a mistake -- a
floor lost to a boss, a reward left behind. What a run pays, as the
report prints it, counts `total + missed`, since it stands for what a
run pays played through; `total` stays what was paid. Say in `notes`
what was missed.

**A lost run that still counts as whole fills its own `missed`** where
the cell is empty: the lost fight's payout and every boss after it, as
the latest cleared run of that season part paid them --
`chaos_estimate.missed`, which also says when a lost run counts. A
cell you filled is kept, and flagged where the two disagree.

The columns this script owns:

| column    | what it says                                                  |
| --------- | --------------------------------------------------------------- |
| `date`    | when the run was cleared, UTC                                   |
| `season`  | the Galactic Disaster season it ran in                          |
| `part`    | which part of the season: the shop page open when it cleared   |
| `chaos`   | which Chaos it was, by the stage id its clear names -- `chaos_estimate.CHAOS_NAMES`, else the game client's name (`chaos_estimate.chaos_names`) |
| `door`    | how it was entered: `Galactic Disaster`, `Zero System` or `own screen` (a base-game Chaos's) |
| `difficulty` | the number ending the list id it was entered with (`6`), `Disaster` for the one of that name, or a Zero System map's level (`lv80`) |
| `floors`  | the map's floors as its entry gives them (`floor_info`): `0-28`, the last being the second boss's; `?` for a run filed before runs kept them |
| `special` | a Zero System map's special options, by `chaos_estimate.ZERO_SPECIALS` where named, else the game client's name (`zero_special_name`) |
| `options` | a Zero System map's bonus and penalty options: `b001 p112` |
| `rolled`  | the bonus and penalties the run rolled, any door, as effects: `ELITE_ADD:p008 CREDIT_DOWN:p016` |
| `amplified` | how many of the season's `Memory Resonance Amplification` nodes were in force: each pays +1% of the season's currency (`chaos_estimate.run_nodes`); `?` for a run filed before runs kept their effects |
| `partners` | each combatant's partner and its limit break, in team order: `Sig LB2, Peko LB0, Nyx LB4`, `DA` after one Distortion Adaptation assigned in place of your own (`Peko LB0 DA`); `?` for a run filed before runs kept them |
| `invasion` | what the partners' Exploration Passives raised the Invasion chance by, in the game's words: `+16%` of the base chance (`chaos_estimate.run_raise`); empty for none, and for a run played before the passives came; `?` where `partners` is |
| `mode`    | `delegated`, played by the Delegation Module down one path, or `ordinary` |
| `client`  | the game client and data patch it ran on: `cznlive 1.464 r688`  |
| `total`   | what the run paid in the season's currency                      |
| `payouts` | every payout in order, `floor:spot:amount`, `+mark` for a mark; one no capture saw, which the clear restated, after them with `~` (`?` for a floor unknown) |
| `marked`  | the fights carrying a mark, paid or not: `k5:2 e:1`             |
| `marked_at` | the same by the spot each was met on: `battle.k5:1 elite.k5:1` |
| `fought`  | the fights, by spot: `battle:11 elite:4 boss:3`; `unknown` is a fight a `?` encounter offered, `break_in` a hidden mini-boss |
| `route`   | every spot entered, fight or not, by type: `battle:11 elite:3 unknown:9 safety:4 supply:2 boss:3`; `?` for a run filed before runs kept it |
| `map`     | each area's map as first sent, by area id: `0: battle:20 elite:6 unknown:17 ... kw.battle:2`, `kw.` the spots marked `keyword_monster` (a Rare Species), `ev.` every spot event the map shows (season 4's Desire events are `ev.dis04_desire_insert`, season 3's Persona Card spots `ev.eidolon_reward`); `path` where the list held one spot a floor -- what a delegated run is sent, its route alone, so only a run played by hand shows the whole map (`capture.manager._chaos_map`); `?` for a run filed before runs kept it |
| `hp`      | the party's lowest and highest HP, as a share of its most, as a fight started: `62-100%` (`capture.manager._chaos_hp`); `?` for a run filed before runs kept it |
| `nightmare` | whether the run was in Nightmare Mode, `on` or `off`: the entry request's `is_psychosis_mode`; `?` for a run filed before runs kept it |
| `opening` | the option picked at the run's opening event, Kyrken's Messenger: `uk_sys_s02_01d_s1` (`capture.manager._chaos_opening`); `?` where no capture saw the pick |
| `1hp_start` | `yes` where that pick set every enemy of the first 3 normal battles to 1 HP (`ONE_HP_START`), else `no`; `?` as `opening` |
| `distortion` | whether Distortion Adaptation was on, `on` or `off`: the entry request's `is_chaos_level_mode` (`capture.manager`, `level_mode`); empty for a door without it, the Zero System and a base-game Chaos's own screen; `?` for a run filed before runs kept it (`distortion_of`) |
| `senectus` | the floor a Senectus broke in on; empty for none (`senectus_of`) |
| `fights_before` | the fights before the Senectus, by spot: `battle:3 elite:1 unknown:1`; in a run without one, every fight it had. Both `?` for a run filed before runs kept their fights in order |
| `lost`    | where a lost run was lost: `floor:spot:non-boss fights left`, `+mark` for a mark |
| `gaps`    | how much of the run a capture saw: empty for all of it; else `started elsewhere` and `resumed N`, what the clear's restatement `recovered`, and `partial:` what stays unknown -- `chaos_estimate.recovery` |
| `SPOT_*`  | the payouts at each kind of spot, `+` between them              |
| `log`     | the capture it was read from                                    |

**What pays is the fight, and the wire names what makes one pay.** A
boss pays a set amount for its floor. Any other fight pays only where
it carries a mark -- the Rare Species, `keyword_tag` 5 (`k5`), or the
Aether Eater, a battle id ending `_e` (`e`) -- and each mark pays a set
amount. So a run's take is set but for how many marked fights it
meets. A hidden mini-boss is a break-in (`b1` is Senectus), paying
nothing of itself; one that breaks in on a Rare Species carries its
keyword, `b1+k5`, and pays as one. A mark the report has never seen is
flagged.

**Each mark is counted once, over what it can be met on**
(`identities`, `counted_over`). A Senectus on a Rare Species is a
Senectus: the keyword is its spot's, and the spot is already counted on
the Rare Species fight before it -- every one captured followed one on
the same floor -- so it adds a second Rare Species payout, not a second
Rare Species. A season's own gimmick -- `k0+k1`, season 3's Persona
Card battle -- is left out of the counts (`SEASON_ONLY`).
Senectus is met once a run at most, so it is counted over runs; every
other mark over the kinds of ordinary fight it has been met on -- the
Aether Eater over battles alone, which is where the client puts all of
its battles, the Rare Species over battles and Elites. A mark's `a
run` is its count over runs, so one met twice in a run counts twice;
`runs met` is the runs that met it at all.

**Every rate is read over several pools** (`POOLS`): one map played
one way, one map, every map shaped by the same season's Effect
(`effect_season`: a season's Chaos, or any Chaos given that season's
Effect in the Zero System), every map. A
strict pool mixes in nothing -- no other map's mix of fights, no other
mode's choice of path -- and a loose one has the runs to say
something; where they agree, the mixing did no harm. A map pool needs
`FEWEST_POOL_RUNS` whole runs, and a pool holding the same runs as a
stricter one is not shown again.

**The report after the table reads every amount at 0 nodes**, each
payout read back at its run's own `amplified` nodes
(`chaos_estimate.base_of`), the third boss as paid: what a node bought
is not a change, and the report is there to catch the game's own.

**A boss is named by its place in the run**, not its floor, since
each season's map puts them elsewhere: `boss 1` ends the first area,
`boss 2` the last floor the entry's `floors` names, `boss 3` is the
first past it (`boss_orders`). Every map captured fits: season 4's 17,
34 and its hidden area's 37, season 5's 17, 28 and 31, the first two
paying 144 at 0 nodes and the third an unscaled 60. The 60 is the
check on the order: a third boss paying otherwise, another boss paying
60, and a boss outside the order are flagged.

Its tables, in order: what a whole run pays played through, by part
and season; each set amount that differs at 0 nodes from the last run
that paid it, with what else changed between the two; what pays and
how often each mark was met, by season part and game version; each
season against the next, each mark on battles and Elites apart, since
another map's mix of the two moves a rate a fight on its own, then
each step between parts and between game versions that shows a
possible shift (`STEPS`); and where each Chaos puts its bosses, every
Chaos but a season's own on one `offseason` row while they keep one
pattern, one that breaks it on a red `exception` row of its own.

**The report pools by default; `--full` shows every row** (`FULL`).
Pooled, a part is one row unless a version step in it shifts; the rate
tables show each Effect's pool and every map's, a single map only as a
red `exception` where its rate differs from the rest of its Effect's;
the ELITE_ADD tables put every level on one `with` row; the other
Chaos share a row by when they were played, each season's offseason
and the preseason apart -- the preseason pays nothing, its shop not
yet open -- a Chaos whose bosses pay otherwise as an exception.
Flagged above them, besides the bosses: a payout no whole amount at 0
nodes comes to, which would be the 1% a node rule failing, a payout
with no mark, and a mark never seen before.

**A mark's rate is also tested for a shift in time**, taking a change
to be sudden and lasting, as a balance patch is: across the whole runs
in order, the split into a before and an after that fits best, kept
only if shuffling the runs rarely fits as well (`shifts`). Senectus,
met once a run at most, is tested run by run, met or not; every other
mark fight by fight. A run inside one of `chaos_estimate.RATE_EVENTS`
-- something that raised the rates for a while -- is left out. Last,
the figures the Checklist's season estimate ships with
(`chaos_estimate.SHIPPED`), as the runs measure them, for the release
step to copy: a line is green where it matches what ships, yellow,
with what ships beside it, where it differs. A season with few runs
borrows the season before's for its mark rates (`measured_figures`).

**A rate a run is not a rate a fight, and a map's own mix of fights can
move the first alone.** Season 5's Chaos -- and any Chaos given its
special option in the Zero System -- makes every floor after the first
boss an Elite or an Unidentified Area floor. Elite floors turn up as
often as before, so a run holds fewer ordinary battles and meets fewer
marks, with no mark's rate a fight moving. Read across that change, the
per-run figures and `shipped_figures` fall, and the shift test, which
takes battle and Elite fights together, can report a shift for a mark
met more on one kind than the other: the Aether Eater has only been met
on battles. That is the map, not the rates. The rates table's `on
battles` and `on Elites` read each kind of fight apart, and `special`
says which runs
had the option. Expect it at the end of season 5, against season 4's
runs, and again at the end of season 6, against season 5's.

**The skill trees move rates as they are levelled, and a Zero System
map's penalties move the mix of fights.** Every run records the Zero
System effects in force (`Addon._chaos_setup`): the account's Zero
System improvements, `ZERO_BREAK_IN_RATEUP__*` among them, in every
run; the season's own tree in its Galactic Disaster runs, where season
4's `ZERO_ENCOUNTER_RATEUP__COUNT_RARITY` node was taken between 09-07
and 09-17 -- none of the season's encounter-rate nodes is for a mark,
as read in game; and a map's penalties. A shift that lines up with one
of these is theirs.

**A partner can raise the Invasion chance.** The Exploration Passives,
which came with Rossweisse's patch (`chaos_estimate.PASSIVES_FROM`),
give some partners Danger Intuition --
Sig and Peko -- adding to Senectus's chance each time the run checks
for one. A run meets Senectus at most once and each missed check raises
the next one's chance, so the raise moves a run's chance by less than
the game's "+8%" says (`chaos_estimate.invasion_chance`). `invasion`
says each run's raise. The rates table and its shift test leave the
raised runs out of the break-in marks, the Senectus table after it
reads every run at its own raise, and `shipped_figures` reads the
break-in marks back to no raise, as `chaos_estimate.SHIPPED` keeps them.

**A Galactic Disaster run rolls a bonus and penalties as a codex
does**, with no choice of three, and `rolled` names every run's,
whichever door. `ELITE_ADD` among them adds Elite spaces to the map by
its level: `p005` to `p008` add 2, 4, 6 and 8, the client's
`zero_system_eff` says (`ELITE_ADD_SPACES`). Taking ordinary battles
away is what would move the Aether Eater, met only on them, so the
mark rates are followed by the spots a run entered at each level and
without it, fights or not (`route`), for each map and mode that has
runs at more than one; and by each area's whole map at each level
(`map`), where the replacing shows apart from the route: only a run
played by hand is sent its whole map, a delegated one its route alone.

**How a run's rolls and path were chosen.** A Galactic Disaster run's
rolls are as the game dealt them: the maintainer does not reroll its
codex. A Zero System map is picked from three, so how often its runs
carry a penalty says nothing about how often one is rolled, though a
run's fights with it still compare. The Delegation Module takes the
path with the most floors carrying the season's effect, favouring the
floors that open the special boss on floor 17 and the extra boss on
36; season 3's effect sits only on fights, so its delegated runs meet
more of them. A manual run follows the player's aim for it -- Events
and Elites sought, rests without a shop avoided. So a figure a run
belongs to its mode, which `mode` keeps apart, and a rate a fight is
what every run shares.

**A season is named by the run, not by its currency.** Each season pays
in an item id of its own, and the capture names the season a run
cleared in from the Great Rift standings; the currency is then whatever
that run was paid most of. `CURRENCY` places only a run no standings
had been read before. A season's parts are dated the way the Checklist
dates its shop pages, for the season live in the newest snapshot; a
row keeps the part it was given once the season is over.

**What each season's Chaos adds**, as the maintainer played them and
the wire shows them (`wire:` where a capture bears it out). A season's
gimmick can move a rate a run with no rate a fight moving, so a new
season's goes here before its runs are read. Every map has a first
area, the Outskirts, ending on the first boss on floor 17, and a
second, the Center, ending on the second boss on the last floor the
entry names.

- **Season 1 (Laboratory 0).** One or two warp points in each area,
  one enterable in each, leading to a map of their own. wire: the warp
  map was 3 floors in the Outskirts, its last a fight, and 3 or 4 in
  the Center (two Elites, or three battles, then an Unidentified Area
  floor); either way the run came out 3 floors above where it went in.
  Part 2 adds a third boss after the Center, part 3 a second one, the
  first becoming an Elite -- wire: an Elite on 37 and the third boss on
  40, in every Zero System run of it.
- **Season 2 (Burning Life).** Warp points as season 1's, their maps
  Events that are battles; the second warp can offer a damage check
  fight instead, then a warp holding a third-boss-type enemy. wire: 2
  warp floors, out 1 floor above the way in. Part 3 adds a third boss
  after the Center, with no Elite before it from here on.
- **Season 3 (Theater of Illusions).** Persona Card battles, `k0+k1`,
  on battles and Elites alike; the map marks their spots with an
  `eidolon_reward_tag_id` (`map`'s `ev.eidolon_reward`). Part 2 can swap
  the second boss for
  another (wire: `base_00296` for `base_00066`), part 3 adds a third
  boss after the Center.
- **Season 4 (The Kaleidoscope Hatchery).** Any battle or Unidentified
  Area can carry a Desire event: once it is done, a choice of a Desire
  card of one type, a Desire card of any, or leaving. wire: the map
  marks those spots `event_id` `dis04_desire_insert` (`map`'s
  `ev.`), and the season's tree has a node adding more
  (`ZERO_DESIRE_SPOT_ADD`). Part 2
  can swap the second boss (wire: from part 3 on, every run's was
  `base_00305`, not the listed `base_00109`, paying the same), part 3
  adds a third boss in a hidden area of 3 fixed floors.
- **Season 5 (Celestial Bulwark).** The Center is Elites and
  Unidentified Areas, with rests and a supply spot, and 11 floors where
  the others have 17; the third boss is there from the start, three
  floors after the second, and is drawn from past seasons' bosses and
  a Sortie's (wire: `base_00317`, `base_00282`, `base_00296`). Its
  Effect, given to
  another Chaos in the Zero System, does the same there.

A past season's Chaos in the Zero System pays the live currency for
its first two bosses alone, at its own lower amounts; its third boss
has paid nothing.

Nothing here writes to `snapshots/`; the archive is read in place.
"""
import collections
import datetime
import glob
import gzip
import importlib.util
import io
import itertools
import json
import math
import os
import random
import re
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "Vribbels"
# Where the script was started, before it moves to the source folder:
# `--out` and `--data` are read from there.
LAUNCHED_IN = Path.cwd()
sys.path.insert(0, str(SOURCE))
os.chdir(SOURCE)

# The table, and the folder the capture keeps its snapshots, runs and
# logs in; `--out` and `--data` set another (`main`).
OUT = ROOT / "docs" / "chaos_runs.tsv"
DATA = "snapshots"

# The season currencies seen so far. Only a run no standings named a
# season for is placed by this; see the module docstring.
CURRENCY = {3920001: "s01", 3920002: "s02", 3920006: "s03", 3920031: "s04",
            3920032: "s05", 3920049: "s06"}

# What this script fills in. Anything after them in an existing file
# is the maintainer's and is carried over by `date`.
OWNED = ["date", "season", "part", "chaos", "door", "difficulty",
         "floors", "special", "options", "rolled", "amplified", "partners",
         "invasion", "mode", "client", "total", "payouts", "marked",
         "marked_at", "fought", "route", "map", "hp", "nightmare",
         "opening", "1hp_start", "distortion", "senectus", "fights_before",
         "lost", "gaps"]
# The opening event's rewards that set every enemy of the first 3
# normal battles to 1 HP: the client's `nb_en_00658` adds stage effect
# `scs_00041`, "For 3 Normal Battles, changes HP of all monsters to 1"
# (`stagecs_mystery_01`). It is no option's own reward: Kyrken's
# Messenger adds it, as a bonus, to one of the three options it offers
# (`god_opt_select_bonus_reward`), whatever that option's own reward --
# +20% max HP, 100 Credits, a Rare Equipment and the rest.
ONE_HP_START = ("nb_en_00658",)
# The effect ids a run's rolled bonus and penalties come as, whichever
# door it was entered by.
ROLLED = (("zero_orb_bonus_", "b"), ("zero_orb_penalty_", "p"))
# **A season's skill tree raises what its Chaos pays.** The Environment
# Variables tree, bought with Memory of Light, holds small nodes called
# Memory Resonance Amplification, each `Increase <the season's
# currency> Gain Amount by 1%`: an effect of `game_client.AMPLIFY_GROUP`,
# the % its second option and the currency its third (the client's
# `zero_orb_season_skilltree` and `zero_system_eff` tables). A season's
# own nodes are `zero_season_s<N>_skill_...`, and only they raise its
# currency, so a run counts its own season's alone
# (`chaos_estimate.run_nodes`).

# Colour for a terminal; none where the output goes to a file or a pipe,
# or NO_COLOR is set.
COLOUR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
if COLOUR and sys.platform == "win32":
    # NOT dead code: an empty command is what switches a Windows console
    # to reading the colour codes rather than printing them.
    os.system("")
HEADING, FLAG, GOOD, QUIET = "1;36", "33", "32", "90"


def paint(text, code):
    """`text` in an ANSI colour, where `COLOUR` allows one."""
    return "\033[%sm%s\033[0m" % (code, text) if COLOUR else text
# The maintainer's column the summary reads: see the module docstring.
MISSED = "missed"
SPOT_COLUMN = "SPOT_TYPE_"
# What a payout no capture saw carries in `payouts` and the `SPOT_*`
# cells: the clear restated it (`gaps_of`). Read back by nothing that
# measures a payout -- it is placed by those, not seen.
RECOVERED = "~"

# The marks by the game's names; one missing here is new, and flagged.
# `k0+k1` is season 3's Persona Card battle, which carries both tags and
# an `eidolon_keyword_pool` (the client's eidolon cards are the Persona
# Cards): one mark, `identities`.
MARKS = {"k5": "Rare Species", "e": "Aether Eater", "b1": "Senectus",
         "k0+k1": "Persona Card", "k0": "Persona Card tag 0",
         "k1": "Persona Card tag 1"}

# A rate comparison with fewer fights than this on either side says
# nothing, and one whose difference is under this many standard errors
# is chance.
FEWEST_FIGHTS = 30
Z_DIFFERS = 2.0

# A shift in a mark's rate needs this many whole runs on each side of
# it, and holds when fewer than this share of shuffled orders split as
# well. The shuffles are seeded, so a run of the script is repeatable.
FEWEST_RUNS = 5
SHIFT_ALPHA = 0.01
SHIFT_TRIALS = 999

from capture.manager import CaptureManager                    # noqa: E402
import chaos_estimate                                          # noqa: E402
import chaos_store                                             # noqa: E402
import game_client                                             # noqa: E402

# Each Chaos's season, by name, for telling the live season's own
# Chaos from a past one: `current`.
CHAOS_SEASONS = dict(chaos_estimate.chaos_names().values())


class _Flow:
    """The one thing `websocket_message` reads: the last message."""

    def __init__(self, payload, from_client):
        text = json.dumps(payload)

        class _Msg:
            content = text.encode("utf-8")
            is_text = True
        msg = _Msg()
        msg.text = text
        msg.from_client = from_client

        class _WS:
            messages = (msg,)
        self.websocket = _WS()


def stamp(name):
    """A log's `YYYYMMDD_HHMMSS`, which sorts as its start time does."""
    found = re.search(r"websocket_debug_(\d{8}_\d{6})", name or "")
    return found.group(1) if found else ""


def logs(since=""):
    """(name, lines) for every debug log started at `since` or later,
    oldest first: a run one log leaves open is taken up by the next.

    The archive, then the loose logs -- and the archive only when
    `since` is older than every loose log. Compaction archives the
    oldest logs and leaves the newest loose, so the archive holds
    nothing newer than a loose log, and when `since` is loose walking
    it (a solid stream, decompressed end to end) would find nothing to
    read.
    """
    loose = sorted(glob.glob(os.path.join(glob.escape(DATA),
                                          "websocket_debug_*.jsonl.gz")))
    archive = os.path.join(DATA, "archived_captures.tar.xz")
    if os.path.exists(archive) and not (since and loose
                                        and since >= stamp(loose[0])):
        print(paint("   opening the archive...", QUIET), flush=True)
        with tarfile.open(archive) as tf:
            for member in tf:
                if ("websocket_debug" not in member.name
                        or stamp(member.name) < since):
                    continue
                handle = tf.extractfile(member)
                if handle is None:
                    continue
                raw = handle.read()
                if member.name.endswith(".gz"):
                    raw = gzip.decompress(raw)
                yield os.path.basename(member.name), io.StringIO(
                    raw.decode("utf-8", "replace")).readlines()
    for path in loose:
        if stamp(path) >= since:
            yield os.path.basename(path), read_log(path)


def read_log(path):
    """Every whole line of a loose debug log. **A capture still running
    is writing it**, one gzip member a line, so a read can meet the
    last member half written: that member is dropped, the lines before
    it kept, and the run in progress is left for the next pass, which
    reads this log again (`main`'s `since`)."""
    lines = []
    try:
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
            # One at a time, so the lines read before an EOFError stay.
            for line in fh:
                lines.append(line)  # noqa: PERF402
    except EOFError:
        print(paint("   %s: still being written, read up to its last whole "
                    "line" % os.path.basename(path), QUIET), flush=True)
    return lines


def fresh_addon(work):
    """The real generated addon, built the way a capture builds it."""
    manager = CaptureManager(work, log_callback=lambda *a, **k: None)
    script = manager._generate_addon_script(debug_mode=False)
    spec = importlib.util.spec_from_file_location("_chaos_addon", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return type(module.addons[0])(
        work, dict_path=module.DICT_PATH, log_callback=lambda *a, **k: None,
        debug_mode=False, catalogue_path=work / "cat.json")


def runs_in(lines, addon):
    """Every whole run one log holds, as the capture records them."""
    for line in lines:
        if not line.strip():
            continue
        try:
            frame = json.loads(line)
        except ValueError:
            continue
        try:
            addon.websocket_message(_Flow(
                frame.get("data"),
                frame.get("direction") == "client_to_server"))
        except Exception:                                     # noqa: BLE001
            pass
    return list(addon.chaos_runs)


def snapshots():
    """(runs, newest snapshot): (source, run) for every run the runs'
    own file and the loose snapshots hold, and the newest snapshot's
    contents."""
    stored, note = chaos_store.read(DATA)
    if note:
        print(paint("   ! the runs' file: %s" % note, ALARM))
    runs = [(chaos_store.FILE, run) for run in stored if run.get("closed")]
    newest = None
    for path in sorted(glob.glob(os.path.join(glob.escape(DATA),
                                              "memory_fragments_*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        newest = data
        for run in data.get("chaos_runs") or ():
            if isinstance(run, dict) and run.get("closed"):
                runs.append((os.path.basename(path), run))
    return runs, newest


def season_parts(raw):
    """{season: [when each part opened, first to last]} for every past
    season the Checklist keeps the rounds of (`SUPPLY_ROUNDS`, days, no
    run clearing between a day's start and its maintenance's end), and
    for the season live in `raw`, dated the way the Checklist dates its
    shop pages.

    A past season has to be here: a log of it replayed is stamped by
    the days the client opens the LIVE season's parts on, and its last
    runs would read as a part the season never had."""
    from views import checklist
    past = {name: [datetime.datetime.strptime(day, "%Y-%m-%d").replace(
                       tzinfo=datetime.UTC).timestamp() for day in days]
            for name, days in checklist.SUPPLY_ROUNDS.items()}
    if not raw:
        return past
    try:
        import schedules
        import shop_stock
        group = shop_stock.season_group_of(
            checklist.SEASONAL_SHOP_CATEGORY)
        name, season = schedules.live(group, raw, time.time())
        starts = checklist._page_openings(raw, name, season)
    except Exception:                                         # noqa: BLE001
        return past
    return {**past, **({name: list(starts)} if name and starts else {})}


def short(season):
    """`disaster_s04` as `s04`; None stays None."""
    return str(season).rsplit("_", 1)[-1] if season else None


def part_of(when, season, parts):
    """Which part of `season` a run clearing at `when` fell in, or `?`."""
    starts = parts.get(season)
    if not starts:
        return "?"
    opened = sum(1 for start in starts if start <= when)
    return "part %d" % opened if opened else "preseason"


def currency_of(run):
    """The item a run was paid most of, which is its season's currency."""
    paid = collections.Counter()
    for _floor, _spot, _mark, item, amount in run.get("paid") or ():
        paid[item] += amount
    return paid.most_common(1)[0][0] if paid else None


def token(floor, spot, mark, amount):
    """One payout as the `payouts` column writes it."""
    return "%s:%s:%s%s" % (floor, str(spot).lower(), amount,
                           "+" + mark if mark else "")


def payouts_of(cell, recovered=False):
    """(floor, spot, amount, mark) per payout in a `payouts` cell, one
    no capture saw (`RECOVERED`) left out unless `recovered`."""
    out = []
    for part in (cell or "").split():
        if part.endswith(RECOVERED):
            if not recovered:
                continue
            part = part[:-len(RECOVERED)]
        where, _, mark = part.partition("+")
        pieces = where.split(":")
        if len(pieces) != 3 or not pieces[2].isdigit():
            continue
        out.append((pieces[0], pieces[1], int(pieces[2]), mark))
    return out


def counts_of(cell):
    """{name: n} from a `marked` or `fought` cell."""
    out = {}
    for part in (cell or "").split():
        name, _, n = part.rpartition(":")
        if n.isdigit():
            out[name] = int(n)
    return out


def lost_token(lost):
    """A run's `lost` as the column writes it: `floor:spot:left`, and
    `+mark` for a mark; '' for a cleared run."""
    if not isinstance(lost, (list, tuple)) or len(lost) < 4:
        return ""
    floor, spot, mark, left = lost[:4]
    return "%s:%s:%s%s" % (floor, str(spot).lower(), left,
                           "+" + mark if mark else "")


def lost_of(cell):
    """A `lost` cell back as the capture's [floor, SPOT, mark, left], or
    None."""
    where, _, mark = (cell or "").partition("+")
    pieces = where.split(":")
    if (len(pieces) != 3 or not pieces[0].lstrip("-").isdigit()
            or not pieces[2].isdigit()):
        return None
    return [int(pieces[0]), pieces[1].upper(), mark, int(pieces[2])]


# The doors a run comes in by, as the `door` column names them.
DOORS = {"disaster": "Galactic Disaster", "zero_orb": "Zero System",
         "chaos": "own screen"}


# The difficulty above the numbered ones, as the game and the
# `difficulty` column name it.
HARD = "Disaster"


def difficulty_of(run):
    """A run's difficulty as the `difficulty` column writes it: the
    number ending the list id a base-game or Galactic Disaster Chaos is
    entered with (`embody_chaos_04_06` is 6), `HARD` for
    `disaster_hard_s06_01` (`Disaster 2` were there a second), a Zero
    System map's level
    (`lv80`), '?' where the record holds neither: season 4's runs at
    difficulty 8 entered `disaster_s04_08`. A Zero System map's
    difficulty is set when it is made and is not on the map; its level
    rises with each clear (`docs/capture_pipeline.md`, *The Zero
    System's codex*)."""
    codex = run.get("codex")
    if isinstance(codex, dict) and codex.get("lv") is not None:
        return "lv%s" % codex["lv"]
    hard = chaos_estimate.hard_level(run)
    if hard is not None:
        return HARD if hard == 1 else "%s %d" % (HARD, hard)
    tail = str(run.get("difficulty") or "").rsplit("_", 1)[-1]
    return str(int(tail)) if tail.isdigit() else "?"


def on_hard(row):
    """Whether a row's run was on the difficulty named `HARD`."""
    return (row.get("difficulty") or "").startswith(HARD)


def short_option(option):
    """A codex option as the `options` column writes it:
    `zero_orb_bonus_001` as `b001`, `zero_orb_penalty_112` as `p112`."""
    for prefix, letter in (("zero_orb_bonus_", "b"),
                           ("zero_orb_penalty_", "p")):
        if str(option).startswith(prefix):
            return letter + str(option)[len(prefix):]
    return str(option)


def rolled_of(run):
    """A run's rolled bonus and penalties as the `rolled` column writes
    them: `ELITE_ADD:p008`, the effect's group and its id, in the
    order the run's effects were filed. `?` for a run filed before
    runs kept their effects."""
    if "effects" not in run:
        return "?"
    out = []
    for group, eid, _values in run.get("effects") or ():
        for prefix, letter in ROLLED:
            if str(eid).startswith(prefix):
                name = str(group).split("__")[0]
                name = name.removeprefix("ZERO_")
                out.append("%s:%s%s" % (name, letter,
                                        str(eid)[len(prefix):]))
    return " ".join(out)


def amplified_of(run, season):
    """How many of `season`'s amplification nodes a run had in force,
    as the `amplified` column writes it (`chaos_estimate.run_nodes`);
    `?` for a run filed before runs kept their effects, 0 for a season
    the row cannot name."""
    number = int(season[1:]) if str(season)[1:].isdigit() else -1
    held = chaos_estimate.run_nodes(run, number)
    return "?" if held is None else str(held)


def partners_of(run):
    """A run's partners as the `partners` column writes them, in team
    order: `Sig LB2, Peko LB0, Nyx LB4`, `DA` after one Distortion
    Adaptation assigned in place of the player's own (its slot's flag in
    `chaos_level_mode_custom_supporter_info`, which runs in team order
    as the partners do); `?` for a run filed before runs kept their
    partners."""
    if "partners" not in run:
        return "?"
    from game_data.partners import PARTNERS
    mode = run.get("level_mode")
    assigned = (mode.get("custom_supporters") if isinstance(mode, dict)
                else None) or ()
    return ", ".join(
        "%s LB%s%s" % ((PARTNERS.get(res_id) or {}).get("name") or res_id,
                       limit_break or 0,
                       " DA" if i < len(assigned) and assigned[i] is True
                       else "")
        for i, (res_id, limit_break, *_rest) in enumerate(run["partners"]))


def invasion_of(run):
    """What a run's partners raised its Invasion chance by, as the
    `invasion` column writes it: in the game's words, a share of the
    base chance (`+16%`); empty for no raise, `?` where the run kept no
    partners (`chaos_estimate.run_raise`)."""
    raised = chaos_estimate.run_raise(run)
    if raised is None:
        return "?"
    return "+%g%%" % round(raised * 100 / chaos_estimate.INVASION_BASE, 2) \
        if raised else ""


def raise_of(row):
    """A row's Invasion raise in points, off its `invasion` cell: 0 for
    none, None for `?`."""
    cell = (row.get("invasion") or "").strip()
    if cell == "?":
        return None
    found = re.fullmatch(r"\+([\d.]+)%", cell)
    return float(found.group(1)) * chaos_estimate.INVASION_BASE / 100 \
        if found else 0.0


def met_of(row):
    """Whether a row's run met Senectus: a break-in mark in `marked`."""
    return any(chaos_estimate.is_invasion(mark) and n
               for mark, n in counts_of(row.get("marked")).items())


def map_of(run):
    """A run's `maps` as the `map` column writes them: each area's
    `area: type:n ... kw.type:n [path]`, joined by ` | `; `?` for a run
    filed before runs kept them."""
    if "maps" not in run:
        return "?"
    out = []
    for area, held in sorted((run.get("maps") or {}).items(),
                             key=lambda item: str(item[0])):
        if not isinstance(held, dict):
            continue
        cells = ["%s:%d" % (kind.lower(), n) for kind, n
                 in sorted((held.get("spots") or {}).items())]
        cells += ["kw.%s:%d" % (kind.lower(), n) for kind, n
                  in sorted((held.get("keyword") or {}).items())]
        cells += ["ev.%s:%d" % (event, n) for event, n
                  in sorted((held.get("events") or {}).items())]
        out.append("%s: %s%s" % (area, " ".join(cells),
                                 " path" if held.get("path") else ""))
    return " | ".join(out)


def hp_of(run):
    """A run's party HP as the `hp` column writes it: the lowest and
    highest share of its most HP it had as a fight started, `62-100%`;
    `?` for a run filed before runs kept it, empty for one with no
    fight started."""
    if "hp" not in run:
        return "?"
    shares = [current * 100 / most for _floor, current, most
              in run.get("hp") or () if most]
    if not shares:
        return ""
    return "%d-%d%%" % (math.floor(min(shares)), math.floor(max(shares)))


def distortion_of(run):
    """The `distortion` column: `on` or `off`; empty for a door with no
    Distortion Adaptation, whose entry request carries no
    `is_chaos_level_mode` -- the Zero System's, a base-game Chaos's own
    screen; `?` for a run whose entry no capture read."""
    mode = run.get("level_mode")
    if not isinstance(mode, dict):
        return "?"
    return {True: "on", False: "off"}.get(mode.get("on"), "")


def senectus_of(run):
    """(`senectus`, `fights_before`) as the columns write them: the
    floor each Senectus broke in on, and the fights before the first,
    by spot -- in a run without one, every fight it had, the run's
    whole exposure. `?` both for a run filed before runs kept their
    fights in order."""
    if "fights" not in run:
        return "?", "?"
    fights = run.get("fights") or ()
    floors = [str(floor) if floor is not None else "?"
              for floor, spot, _mark in fights if spot == "BREAK_IN"]
    first = next((i for i, (_f, spot, _m) in enumerate(fights)
                  if spot == "BREAK_IN"), len(fights))
    before = collections.Counter(spot.lower() for _f, spot, _m
                                 in fights[:first])
    return " ".join(floors), " ".join("%s:%d" % pair
                                      for pair in sorted(before.items()))


def maps_of(cell):
    """{area: {"spots": {type: n}, "keyword": {type: n}, "events":
    {event id: n}, "path": bool}} from a `map` cell; {} for `?` or
    empty."""
    out = {}
    for part in (cell or "").split(" | "):
        area, _, rest = part.partition(": ")
        if not rest:
            continue
        held = {"spots": {}, "keyword": {}, "events": {}, "path": False}
        for token in rest.split():
            if token == "path":
                held["path"] = True
                continue
            name, _, n = token.rpartition(":")
            if not n.isdigit():
                continue
            if name.startswith("kw."):
                held["keyword"][name[3:]] = int(n)
            elif name.startswith("ev."):
                held["events"][name[3:]] = int(n)
            else:
                held["spots"][name] = int(n)
        out[area] = held
    return out


def rolled_counts(cell):
    """{group: effect id} from a `rolled` cell, or None for `?`."""
    if (cell or "?") == "?":
        return None
    return dict(part.split(":", 1) for part in cell.split() if ":" in part)


def marked_at_of(cell):
    """{spot: {mark: n}} from a `marked_at` cell."""
    out = collections.defaultdict(dict)
    for part in (cell or "").split():
        where, _, n = part.rpartition(":")
        spot, _, mark = where.partition(".")
        if n.isdigit() and mark:
            out[spot][mark] = int(n)
    return out


def run_of_row(row):
    """A row in the shape the capture records a run, for
    `chaos_estimate`'s readers. A payout the clear restated counts: a
    boss paid while no capture watched still paid, and a lost run is
    whole or not by it."""
    paid = [[int(floor) if floor.lstrip("-").isdigit() else floor,
             spot.upper(), mark, None, amount]
            for floor, spot, amount, mark
            in payouts_of(row["payouts"], recovered=True)]
    end = _map_end(row)
    return {"paid": paid, "lost": lost_of(row.get("lost")),
            "marked": counts_of(row.get("marked")),
            "floors": None if end is None else [0, end]}


def gaps_of(run, recovered, unknown):
    """The `gaps` cell: how much of a run a capture saw. Empty for one
    seen whole; else whether it was taken up again and how often, or
    entered while no capture watched, then what the clear's restatement
    `recovered` (`chaos_estimate.recovery`) and what stays unknown, the
    run then `partial`."""
    said = []
    if run.get("started_elsewhere"):
        said.append("started elsewhere")
    resumed = [when for when in run.get("resumed") or () if when]
    if resumed:
        said.append("resumed %d" % len(resumed))
    if recovered:
        said.append("recovered " + " ".join(
            token("?" if floor is None else floor, spot, mark, amount)
            for floor, spot, mark, amount in recovered))
    if unknown:
        said.append("partial: " + "; ".join(unknown))
    return ", ".join(said)


def row_of(run, source, parts, kinds=None):
    """One run as {column: cell}, over the columns this script owns.
    `kinds` is {season: `chaos_estimate.payout_kinds`}, which places a
    payout no capture saw (`gaps_of`); without it nothing is placed."""
    currency = currency_of(run)
    season = short(run.get("season")) or CURRENCY.get(currency, "?")
    paid = [p for p in run.get("paid") or () if p[3] == currency]
    recovered, unknown = chaos_estimate.recovery(
        run, (kinds or {}).get(run.get("season")) or {})
    part = part_of(run["closed"], run.get("season"), parts)
    # The capture's own stamp, for a season no longer live.
    if part == "?" and isinstance(run.get("part"), int):
        part = "part %d" % run["part"] if run["part"] else "preseason"
    row = {
        "date": datetime.datetime.fromtimestamp(
            run["closed"], datetime.UTC).strftime("%Y-%m-%d %H:%M"),
        "season": season,
        "part": part,
        "chaos": chaos_estimate.chaos_name(run),
        "door": DOORS.get(run.get("via", "disaster"), run.get("via")),
        "difficulty": difficulty_of(run),
        "floors": "-".join(map(str, run["floors"]))
                  if isinstance(run.get("floors"), list)
                  and len(run["floors"]) == 2 else "?",
        "special": "+".join(chaos_estimate.zero_special_name(s)
                            for s in (run.get("codex") or {}).get(
                                "special") or ()),
        "options": " ".join(
            short_option(o) for kind in ("bonus", "penalty")
            for o in (run.get("codex") or {}).get(kind) or ()),
        "rolled": rolled_of(run),
        "amplified": amplified_of(run, season),
        "partners": partners_of(run),
        "invasion": invasion_of(run),
        "mode": ("delegated" if run.get("delegated") else "ordinary")
                if "delegated" in run else "?",
        "client": run.get("client") or "?",
        "total": str(sum(amount for *_rest, amount in paid)
                     + sum(amount for *_rest, amount in recovered)),
        # A payout the clear restated and no capture saw carries `~`.
        "payouts": " ".join(
            [token(floor, spot, mark, amount)
             for floor, spot, mark, _item, amount in paid]
            + [token("?" if floor is None else floor, spot, mark, amount)
               + RECOVERED for floor, spot, mark, amount in recovered]),
        "marked": " ".join("%s:%d" % item for item in
                           sorted((run.get("marked") or {}).items())),
        "marked_at": " ".join(
            "%s.%s:%d" % (spot.lower(), mark, n)
            for spot, marks in sorted((run.get("marked_at") or {}).items())
            for mark, n in sorted(marks.items())),
        "fought": " ".join("%s:%d" % (spot.lower(), n) for spot, n in
                           sorted((run.get("fought") or {}).items())),
        "route": " ".join("%s:%d" % (spot.lower(), n) for spot, n in
                          sorted((run.get("route") or {}).items()))
                 if "route" in run else "?",
        "map": map_of(run),
        "hp": hp_of(run),
        "nightmare": {True: "on", False: "off"}.get(run.get("nightmare"), "?"),
        "opening": (run.get("opening") or {}).get("picked") or "?",
        "1hp_start": ("yes" if set(ONE_HP_START) & set(
            run["opening"].get("rewards") or ()) else "no")
        if isinstance(run.get("opening"), dict) else "?",
        "distortion": distortion_of(run),
        "senectus": senectus_of(run)[0],
        "fights_before": senectus_of(run)[1],
        "lost": lost_token(run.get("lost")),
        "gaps": gaps_of(run, recovered, unknown),
        "log": source,
    }
    by_spot = collections.defaultdict(list)
    for _floor, spot, _mark, _item, amount in paid:
        by_spot[SPOT_COLUMN + str(spot)].append(str(amount))
    for _floor, spot, _mark, amount in recovered:
        by_spot[SPOT_COLUMN + str(spot)].append(str(amount) + RECOVERED)
    for column, amounts in by_spot.items():
        row[column] = "+".join(amounts)
    return row


def current(row):
    """Whether a row is a run of its own season's Chaos -- what the
    means, the report and the shipped figures are about. A base-game
    Chaos never is. A row that cannot name its Chaos came the Galactic
    Disaster's way unless its stage is a bare number, which only an
    unnamed Chaos leaves."""
    name = row.get("chaos") or "?"
    if name in CHAOS_SEASONS and CHAOS_SEASONS[name] is None:
        return False
    season = CHAOS_SEASONS.get(name)
    if season is None:
        return not name.isdigit()
    return season == "disaster_" + row["season"]


def merge(rows, found, parts, theirs, full):
    """{date: row}: the file's `rows` with each run `found` -- (run, the
    log or snapshot it came from) -- written over its own, the
    maintainer's columns `theirs` kept. `full` rebuilds every row from
    what was found."""
    kept = {} if full else dict(rows)
    found = list(found)
    every = [run for run, _source in found]
    kinds = {season: chaos_estimate.payout_kinds(every, season)
             for season in {run.get("season") for run in every}}
    for run, source in found:
        row = row_of(run, source, parts, kinds)
        old = rows.get(row["date"], {})
        # A row a log was replayed into stays as it is against the
        # capture's own record of the same run: the replay runs today's
        # capture code, and the record kept whatever the code of its day
        # did -- a break-in it could not see, fields it did not keep.
        if not full and stamp(old.get("log")) and not stamp(source):
            continue
        # A part is dated only while its season is live; a row read
        # again after keeps the one it was given.
        if row["part"] == "?" and old.get("part") not in (None, "", "?"):
            row["part"] = old["part"]
        if stamp(old.get("log")) and not stamp(source):
            row["log"] = old["log"]
        kept[row["date"]] = {**{c: old.get(c, "") for c in theirs}, **row}
    return kept


def existing():
    """(header, {date: {column: cell}}) from the file as it stands."""
    if not OUT.exists():
        return [], {}
    lines = OUT.read_text(encoding="utf-8").splitlines()
    if not lines or "log" not in lines[0].split("\t"):
        return [], {}
    header = lines[0].split("\t")
    rows = {}
    for line in lines[1:]:
        cells = line.split("\t")
        if cells and cells[0]:
            cells += [""] * (len(header) - len(cells))
            rows[cells[0]] = dict(zip(header, cells, strict=False))
    return header, rows


def missed_of(row):
    """What a run lost to a mistake: the `missed` cell, blank for none."""
    cell = (row.get(MISSED) or "").strip()
    if not cell:
        return 0
    try:
        return int(cell)
    except ValueError:
        print(paint("   ! %s: `%s` is %r, not a number -- counted as 0"
                    % (row["date"], MISSED, cell), ALARM))
        return 0


# -------------------- the report's tables --------------------

# What an amount and a count are painted in.
AMOUNT, COUNT = "32", "35"
# The marks' order in the tables, before any other.
MARK_ORDER = ("e", "b1", "k5", "k0+k1", "b1+k5")
# How many whole runs a Chaos needs for the Senectus table to read its
# checks; those with fewer are summed on one line.
FEWEST_INVASION_RUNS = 3
# What every third boss captured has paid, at any nodes: what
# `changes` holds a third boss to, and a 60 from any other boss is
# flagged.
THIRD_BOSS_PAYS = 60


def _segments(cell):
    """A grid cell as [(text, colour or None)]."""
    return cell if isinstance(cell, list) else [(str(cell), None)]


def _visible(cell):
    return sum(len(text) for text, _code in _segments(cell))


def _numeric(text):
    """Whether a cell reads as a number, and is right-aligned."""
    return bool(re.fullmatch(r"[-+]?[\d.,/%]+", text.strip()))


def grid(rows, head=(), indent="   ", align=None, joins=None):
    """Print `rows` -- lists of cells, each a string or [(text, colour)]
    segments -- as columns as wide as their widest cell, `head` above
    them in bold. A heading may be (text, span), over several columns.
    `align` is {column: "l" or "r"}, where unset a number right and all
    else left; `joins` {column: the gap after it}, two spaces where
    unset."""
    body = [list(row) for row in rows]
    heads = [cell if isinstance(cell, tuple) else (cell, 1) for cell in head]
    count = max([len(row) for row in body] + [sum(s for _t, s in heads)])
    if not count:
        return
    for row in body:
        row += [""] * (count - len(row))
    gaps = [(joins or {}).get(i, "  ") for i in range(count - 1)] + [""]
    widths = [max([_visible(row[i]) for row in body] + [0])
              for i in range(count)]
    spans, at = [], 0
    for text, span in heads:
        spans.append((text, range(at, at + span)))
        at += span
    for text, columns in spans:
        room = sum(widths[i] for i in columns) + sum(
            len(gaps[i]) for i in columns[:-1])
        widths[columns[-1]] += max(0, len(text) - room)

    def side(i, plain):
        return (align or {}).get(i) or ("r" if _numeric(plain) else "l")

    if spans:
        out = []
        for text, columns in spans:
            room = sum(widths[i] for i in columns) + sum(
                len(gaps[i]) for i in columns[:-1])
            right = len(columns) == 1 and all(
                side(columns[0], "".join(t for t, _c in _segments(row[
                    columns[0]]))) == "r" for row in body
                if _visible(row[columns[0]]))
            pad = " " * (room - len(text))
            out.append((pad + paint(text, "1") if right and body
                        else paint(text, "1") + pad) + gaps[columns[-1]])
        print((indent + "".join(out)).rstrip())
    for row in body:
        out = []
        for i, cell in enumerate(row):
            segments = _segments(cell)
            plain = "".join(t for t, _c in segments)
            text = "".join(paint(t, c) if c else t for t, c in segments)
            pad = " " * (widths[i] - _visible(cell))
            out.append((pad + text if side(i, plain) == "r" else text + pad)
                       + gaps[i])
        print((indent + "".join(out)).rstrip())


def heading(text):
    print()
    print(paint("   " + text, HEADING))


def _number(value):
    """An amount as printed: whole where it is whole."""
    return "%d" % value if float(value).is_integer() else "%.1f" % value


def _amounts(values):
    return [("/".join(_number(v) for v in sorted(values)), AMOUNT)]


def _count(k, n):
    return [("%d/%d" % (k, n), COUNT)]


def _version(client):
    """`cznlive 1.837 r126` as `1.837 r126`."""
    return str(client or "?").replace("cznlive ", "")


def _map_end(row):
    """The last floor a row's `floors` names -- the second boss's -- or
    None."""
    found = re.fullmatch(r"-?\d+-(\d+)", row.get("floors") or "")
    return int(found.group(1)) if found else None


def boss_orders(row):
    """{floor: name}: each boss floor a row paid on, by its place in the
    run, wherever the map puts it (`chaos_estimate.boss_places`, the
    estimate's own rule): `boss 1` to `boss 3`. A row with no `floors`
    -- a run filed before runs kept them -- is read by the order of its
    boss floors. A boss outside the order is `boss x<floor>`, and
    `changes` flags it."""
    floors = [int(floor) for floor, spot, _a, _m
              in payouts_of(row["payouts"], recovered=True)
              if spot == "boss" and floor.isdigit()]
    return {floor: "boss %d" % place if place else "boss x%d" % floor
            for floor, place in chaos_estimate.boss_places(
                floors, _map_end(row)).items()}


def base_payouts(row, recovered=False):
    """(key, spot, amount at 0 nodes, mark, amount as paid) for each
    payout a row was paid, read back at its run's own nodes
    (`chaos_estimate.base_of`), the third boss as paid: it has never
    moved with the nodes. A boss is keyed by its place in the run
    (`boss_orders`), a mark by itself (`_key`). With `recovered`, the
    payouts the clear restated too. None for a row whose nodes are
    `?`."""
    nodes = str(row.get("amplified") or "")
    if not nodes.isdigit():
        return None
    orders = boss_orders(row)
    out = []
    for floor, spot, amount, mark in payouts_of(row["payouts"], recovered):
        key = _key(floor, spot, mark, orders)
        out.append((key, spot, amount if key == "boss 3"
                    else chaos_estimate.base_of(amount, int(nodes)), mark,
                    amount))
    return out


def _key(floor, spot, mark, orders):
    """What a set amount is kept under: a mark by itself, a boss by its
    place in the run (`boss_orders`), a payout with no mark by its spot
    and floor."""
    if mark:
        return mark
    if spot == "boss":
        return orders.get(int(floor)) if floor.isdigit() else "boss ?"
    return "%s %s, no mark" % (spot, floor)


def _order(keys):
    """Keys in the tables' order: bosses by their place, then the marks
    in `MARK_ORDER`, then the rest."""
    def rank(key):
        found = re.fullmatch(r"boss (x?)(\d+)", key)
        if found:
            return (0, int(bool(found.group(1))), int(found.group(2)), key)
        if key in MARK_ORDER:
            return (1, 0, MARK_ORDER.index(key), key)
        return (2, 0, 0, key)
    return sorted(keys, key=rank)


def _named(key):
    """A set amount's or a mark's name as the report prints it: a key
    `MARKS` names whole by that name, else each of its marks by theirs."""
    if key in MARKS:
        return MARKS[key]
    return " + ".join(MARKS.get(part, part) for part in key.split("+"))


def identities(key):
    """The marks a marked fight counts toward, from its key.

    **A break-in counts as Senectus alone.** One that breaks in on a
    Rare Species carries the spot's keyword (`b1+k5`) and pays as one,
    but the spot is already counted, on the fight before it there:
    every Senectus on a Rare Species captured followed a Rare Species
    battle on the same floor. Counting the keyword again would count
    the spot twice. **A key `MARKS` names whole is one mark**: `k0+k1`,
    season 3's Persona Card battle, which carries both tags. Any other
    key counts toward each of its marks. **A season's own mark counts
    toward nothing** (`SEASON_ONLY`): it is that season's gimmick, met
    only on its map, and says nothing of the rates every season
    shares."""
    if key in MARKS:
        found = [key]
    else:
        parts = key.split("+")
        found = [part for part in parts
                 if chaos_estimate.is_invasion(part)] or parts
    return [mark for mark in found if mark not in SEASON_ONLY]


# The marks of one season's gimmick, left out of the report's counts and
# pay: season 3's Persona Card battles. The table still records them.
SEASON_ONLY = ("k0+k1", "k0", "k1")
FIGHT_SPOTS = ("battle", "elite")


def spots_met(rows):
    """{mark: the kinds of fight it has been met on}, over `rows`' own
    `marked_at` (`identities`)."""
    out = collections.defaultdict(set)
    for row in rows:
        for spot, marks in marked_at_of(row.get("marked_at")).items():
            for key in marks:
                for mark in identities(key):
                    out[mark].add(spot)
    return out


def counted_over(mark, met_on):
    """What a mark's rate is counted over: `run` for a break-in, met
    once a run at most; else the kinds of ordinary fight it has been met
    on (`spots_met`) -- the Aether Eater on battles alone, which is
    where the client puts every one of its battles -- or both where it
    has been met on neither."""
    if chaos_estimate.is_invasion(mark):
        return ("run",)
    return tuple(spot for spot in FIGHT_SPOTS
                 if spot in met_on.get(mark, ())) or FIGHT_SPOTS


def unit(over):
    """`counted_over`'s answer in words: `a run`, `a battle`, `a fight`."""
    if over == ("run",):
        return "a run"
    return "a fight" if len(over) > 1 else "a " + over[0]


def _group_facts(rows):
    """For one group of rows: their amounts at 0 nodes by key, and how
    often each mark was met (`identities`) -- in all, by spot, and in
    how many runs -- beside the ordinary fights by spot and the runs."""
    facts = {"runs": len(rows), "amounts": collections.defaultdict(set),
             "keys": collections.Counter(), "met": collections.Counter(),
             "at": collections.defaultdict(collections.Counter),
             "spots": collections.Counter(), "met_runs": collections.Counter()}
    for row in rows:
        for key, _spot, amount, mark, _raw in base_payouts(row) or ():
            if not mark or identities(key):
                facts["amounts"][key].add(amount)
        fought = counts_of(row.get("fought"))
        for spot in FIGHT_SPOTS:
            facts["spots"][spot] += fought.get(spot, 0)
        here = set()
        for key, n in counts_of(row.get("marked")).items():
            facts["keys"][key] += n
            for mark in identities(key):
                facts["met"][mark] += n
                here.add(mark)
        for spot, marks in marked_at_of(row.get("marked_at")).items():
            for key, n in marks.items():
                for mark in identities(key):
                    facts["at"][mark][spot] += n
        for mark in here:
            facts["met_runs"][mark] += 1
    return facts


def over_of(facts, mark, met_on):
    """(met, out of) for a mark in one group: runs that met it over runs
    for a break-in, else its fights over the fights it is counted over
    (`counted_over`)."""
    over = counted_over(mark, met_on)
    if over == ("run",):
        return facts["met_runs"][mark], facts["runs"]
    return facts["met"][mark], sum(facts["spots"][spot] for spot in over)


def _compound(key):
    """Whether a payout key is a break-in on another mark's spot, which
    the what-pays grid shows beside its marks: `b1+k5`."""
    return "+" in key and key not in MARKS and any(
        chaos_estimate.is_invasion(part) for part in key.split("+"))


def _single(key):
    """Whether a what-pays key takes one column: a boss, or a payout
    with no mark. A mark takes three."""
    return key.startswith("boss") or key.endswith("no mark")


def _pays_keys(every):
    """The what-pays grid's keys over every group's facts: the bosses,
    each mark met, then each break-in on another mark's spot."""
    keys = set()
    for facts in every:
        keys |= {key for key in facts["amounts"] if _single(key)}
        keys |= set(facts["met"])
        keys |= {key for key in facts["keys"] if _compound(key)}
    return _order(keys)


def _pays_cells(keys, facts, met_on):
    """One row's cells for a what-pays grid: a boss's amounts at 0
    nodes, one column; a mark's in three -- its amounts, then how often
    it was met over what it is counted over (`over_of`), `(k` and `/n)`,
    so the counts align on their `/`. A mark met and never paid pays
    nothing (`0`): Senectus alone. A break-in on another mark's spot
    is counted out of every Senectus."""
    cells = []
    for key in keys:
        if _single(key):
            cells.append(_amounts(facts["amounts"][key])
                         if key in facts["amounts"] else "")
            continue
        if _compound(key):
            met = facts["keys"][key]
            out_of = facts["met"][identities(key)[0]]
        else:
            met, out_of = over_of(facts, key, met_on)
        if not met and key not in facts["amounts"]:
            cells += [""] * 3
            continue
        cells += [_amounts(facts["amounts"][key]) if key in facts["amounts"]
                  else [("0", AMOUNT)],
                  [("(", None), (str(met), COUNT)],
                  [("/%d" % out_of, COUNT), (")", None)]]
    return cells


def _pays_layout(keys, lead, met_on):
    """(head, align, joins) for a what-pays grid whose first `lead`
    columns are the row's own: a boss one column, a mark three, each
    mark's heading saying what it is counted over."""
    head, align, joins, at = [], {}, {}, lead
    for key in keys:
        if _single(key):
            head.append(_named(key))
            at += 1
            continue
        if _compound(key):
            first, *rest = key.split("+")
            name = "%s on a %s spot (already counted in %s (%s))" % (
                _named(first), _named("+".join(rest)), _named(first),
                unit(counted_over(first, met_on)))
        else:
            name = "%s (%s)" % (_named(key), unit(counted_over(key, met_on)))
        head.append((name, 3))
        align.update({at: "r", at + 1: "r", at + 2: "l"})
        joins.update({at: " ", at + 1: ""})
        at += 3
    return head, align, joins



def changes(rows):
    """(rows for the changes grid, flags). A row for each set amount,
    read at 0 nodes, that differs from the last run that paid it, with
    what else changed between the two: what a node bought cannot move
    it. A boss is compared by its place in the run, whatever the map.

    Flagged: a third boss paying other than `THIRD_BOSS_PAYS`, and
    another boss paying it -- the two would mean the order and the pay
    no longer agree; a boss outside the map's order; a payout no whole
    amount at 0 nodes comes to; a payout with no mark; and a mark never
    seen before."""
    out, flags, last, unnamed = [], [], {}, set()
    for date in sorted(rows):
        row = rows[date]
        where = ("%s %s" % (row["season"], row["part"]),
                 _version(row.get("client")))
        for mark in counts_of(row.get("marked")):
            for part in mark.split("+"):
                if part not in MARKS and part not in unnamed:
                    unnamed.add(part)
                    flags.append("%s: a mark never seen before, %s -- add "
                                 "it to MARKS once named" % (date, part))
        paid = base_payouts(row)
        if paid is None:
            continue
        for key, spot, amount, mark, raw in paid:
            if not mark and spot != "boss":
                flags.append("%s: %s paid %d -- a paying fight nothing "
                             "names yet" % (date, key, raw))
                continue
            what = _named(key)
            if key.startswith("boss x"):
                flags.append("%s: a boss outside the map's order, on floor "
                             "%s (the map ends on %s), paid %d"
                             % (date, key[6:], _map_end(row), raw))
            elif key == "boss 3" and raw != THIRD_BOSS_PAYS:
                flags.append("%s: the third boss paid %d, not the %d every "
                             "third boss has" % (date, raw, THIRD_BOSS_PAYS))
            elif spot == "boss" and key != "boss 3" \
                    and raw == THIRD_BOSS_PAYS:
                flags.append("%s: %s paid %d, as only third bosses have"
                             % (date, what, raw))
            if not float(amount).is_integer():
                flags.append("%s: %s paid %d at %s nodes, which no whole "
                             "amount at 0 nodes comes to"
                             % (date, what, raw, row["amplified"]))
            if key in last and last[key][0] != amount:
                was, when, there = last[key]
                moved = ["%s -> %s" % (a, b) for a, b in zip(there, where, strict=True)
                         if a != b]
                out.append([date, what, _amounts([was]), _amounts([amount]),
                            [(when, QUIET)], ", ".join(moved)
                            or "nothing else"])
            last[key] = (amount, date, where)
    return out, flags


def _rate_moved(a, b, fewest=FEWEST_FIGHTS):
    """(cell, moved) comparing one rate between two groups, each (met,
    out of); a `too few` cell where either is out of fewer than
    `fewest`."""
    (ka, na), (kb, nb) = a, b
    text = _count(ka, na) + [(" -> ", None)] + _count(kb, nb)
    if min(na, nb) < fewest:
        return text + [(" too few", QUIET)], False
    pa, pb = ka / na, kb / nb
    pooled = (ka + kb) / (na + nb)
    spread = math.sqrt(pooled * (1 - pooled) * (1 / na + 1 / nb)) or 1
    moved = abs((pb - pa) / spread) >= Z_DIFFERS
    return text + [(" MOVED", FLAG) if moved else (" same", GOOD)], moved



# What marks a row that breaks a pattern the others keep, and a line
# opening with `!`, which asks the maintainer for something: a build
# shows those red and repeats them at its end
# (`build_tools/colour_output.py`).
ALARM = "31"


def _boss_cells(members):
    """{boss key: (its floors, its amounts at 0 nodes)} over a group of
    rows, each as a sorted tuple, the third boss as paid."""
    found = collections.defaultdict(set)
    for row in members:
        orders = boss_orders(row)
        for key, spot, amount, _mark, _raw in base_payouts(
                row, recovered=True) or ():
            if spot == "boss":
                found[key].add((next((f for f, k in orders.items()
                                      if k == key), "?"), amount))
    return {key: (tuple(sorted({floor for floor, _a in seen}, key=str)),
                  tuple(sorted({amount for _f, amount in seen})))
            for key, seen in found.items()}


def bosses_table(rows):
    """Print where each Chaos puts its bosses, by their place in the run
    (`boss_orders`), and what each pays at 0 nodes, the third as paid,
    over every row that paid a boss: a row for each season's own Chaos,
    and one, `offseason`, for every other Chaos -- a past season's, or a
    base-game one, through the Zero System or its own screen -- that
    keeps the pattern those others share. One that breaks it, by a boss
    on another floor, paying another amount, or there where the rest
    have none, is an `exception`, in red at the top, on a row of its
    own. The pattern is each boss's most common floors and pay among
    the other Chaoses, its absence counting as one. The last column is
    the Center's last floor, which the entry names and the second boss
    stands on. What the order rule rests on, laid out for checking."""
    own = collections.defaultdict(list)
    other = collections.defaultdict(list)
    for row in rows.values():
        if not any(spot == "boss" for _f, spot, _a, _m in payouts_of(
                row["payouts"], recovered=True)):
            continue
        group = (row["chaos"], row.get("door") or "", row.get("special") or "")
        if current(row):
            own[(row["season"],) + group].append(row)
        else:
            other[group].append(row)
    if not own and not other:
        return
    cells = {("own",) + key: _boss_cells(members)
             for key, members in own.items()}
    cells.update({("other",) + key: _boss_cells(members)
                  for key, members in other.items()})
    keys = _order({key for held in cells.values() for key in held})
    pattern = {}
    for key in keys:
        seen = collections.Counter(cells[("other",) + group].get(key)
                                   for group in other)
        pattern[key] = seen.most_common(1)[0][0] if seen else None
    keeps = [group for group in other if all(
        cells[("other",) + group].get(key) == pattern[key] for key in keys)]
    breaks = [group for group in other if group not in keeps]

    def boss_row(label, chaos, door, special, members, held, colour=None):
        ends = sorted({_map_end(row) for row in members} - {None})
        out = [[(label, colour)] if colour else label, chaos, door, special,
               str(len(members))]
        for key in keys:
            floors, amounts = held.get(key) or ((), ())
            out.append(", ".join(map(str, floors)))
            out.append(_amounts(amounts) if amounts else "")
        return out + ["/".join(map(str, ends)) or "?"]

    heading("Bosses by their place in the run: floor, then pay at 0 nodes "
            "(the third boss as paid)")
    table = [boss_row("exception", *group, other[group],
                      cells[("other",) + group], ALARM)
             for group in sorted(breaks)]
    if FULL:
        table += [boss_row("offseason", *group, other[group],
                           cells[("other",) + group]) for group in sorted(keeps)]
    elif keeps:
        members = [row for group in keeps for row in other[group]]
        doors = sorted({group[1] for group in keeps})
        table.append(boss_row(
            "offseason", ", ".join(sorted({group[0] for group in keeps})),
            ", ".join(doors), "", members,
            {key: pattern[key] for key in keys if pattern[key]}))
    table += [boss_row(*group, own[group], cells[("own",) + group])
              for group in sorted(own)]
    head = ["season", "Chaos", "door", "special", "runs"]
    head += [(_named(key), 2) for key in keys] + ["Center last floor"]
    grid(table, head=head,
         joins={5 + 2 * n: " " for n in range(len(keys))},
         align={5 + 2 * n: "r" for n in range(len(keys))})


def report(rows):
    """The changes run by run, what pays by season part and game version,
    and what moved between one game version and the next."""
    found, flags = changes(rows)
    heading("Changes run by run, at 0 nodes%s" % ("" if found or flags
                                                   else ": none"))
    for line in flags:
        print(paint("   ! " + line, ALARM))
    grid(found, head=["date", "what", "was", "now", "last paid",
                      "since then"] if found else ())

    # A part on one row unless a version step inside it shifts
    # (`_steps`); each version apart with `FULL`.
    by_part = collections.defaultdict(dict)
    for date in sorted(rows):
        row = rows[date]
        by_part["%s %s" % (row["season"], row["part"])][date] = row
    split = {part for part, held in by_part.items()
             if FULL or any(shifted for _step, shifted
                            in _steps(held, dict(STEPS)["version"]))}
    groups, first = collections.defaultdict(list), {}
    versions = collections.defaultdict(list)
    for date in sorted(rows):
        row = rows[date]
        part = "%s %s" % (row["season"], row["part"])
        version = _version(row.get("client"))
        key = (part, version if part in split else "")
        groups[key].append(row)
        first.setdefault(key, date)
        if version not in versions[key]:
            versions[key].append(version)
    groups = {(part, version or ", ".join(versions[(part, version)])):
              members for (part, version), members in groups.items()}
    first = {(part, version or ", ".join(versions[(part, version)])): date
             for (part, version), date in first.items()}
    met_on = spots_met(rows.values())
    facts = {key: _group_facts(members) for key, members in groups.items()}
    order = sorted(groups, key=lambda key: first[key])
    keys = _pays_keys(facts.values())
    heading("What pays, by season part and game version, at 0 nodes, and "
            "how often each mark was met over what it is counted over")
    head, align, joins = _pays_layout(keys, 4, met_on)
    grid([[part, version, str(facts[(part, version)]["runs"]),
           str(sum(facts[(part, version)]["spots"].values()))]
          + _pays_cells(keys, facts[(part, version)], met_on)
          for part, version in order],
         head=["part", "version", "runs", "fights"] + head,
         align=align, joins=joins)

    tiers = {name: _steps(rows, key) for name, key in STEPS}
    heading("From one season to the next: set amounts at 0 nodes, each "
            "mark on battles and Elites apart, Senectus by the run")
    head = ["from", "to", "set amounts", "mark", "on battles", "on Elites",
            "runs met"]
    first_tier, *finer = STEPS
    grid([cells for step, _shifted in tiers[first_tier[0]] for cells in step],
         head=head)
    shown = [(name, step) for name, _key in finer
             for step, shifted in tiers[name] if shifted or FULL]
    if not shown:
        print(paint("   no step between parts or game versions shows a "
                    "possible shift", QUIET))
        return
    print(paint("   Steps between parts and game versions%s:" % (
        "" if FULL else " that show a possible shift"), HEADING))
    grid([[name] + cells for name, step in shown for cells in step],
         head=["step"] + head)


# The steps the report compares the season's own Chaos across, coarsest
# first: each season against the next, then each part, then each game
# version. The first is always shown, the finer ones only where they
# show a possible shift.
STEPS = (("season", lambda row: row["season"]),
         ("part", lambda row: "%s %s" % (row["season"], row["part"])),
         ("version", lambda row: "%s %s %s" % (
             row["season"], row["part"], _version(row.get("client")))))


def _steps(rows, key):
    """[(grid rows, shifted)]: each group of `rows` by `key` against the
    next, in the order they were first played -- the set amounts at 0
    nodes by key, a boss by its place; each mark on each kind of fight
    apart, since a map's own mix of battles and Elites moves a rate a
    fight with no rate a battle moving; Senectus by the run. `shifted`
    where a set amount differs or a rate MOVED."""
    groups, first = collections.defaultdict(list), {}
    for date in sorted(rows):
        label = key(rows[date])
        groups[label].append(rows[date])
        first.setdefault(label, date)
    order = sorted(groups, key=lambda label: first[label])
    facts = {label: _group_facts(members) for label, members in groups.items()}
    out = []
    for a, b in itertools.pairwise(order):
        fa, fb = facts[a], facts[b]
        moved = ["%s %s -> %s" % (_named(key_), "/".join(
            map(_number, sorted(fa["amounts"][key_]))), "/".join(
            map(_number, sorted(fb["amounts"][key_]))))
            for key_ in _order(set(fa["amounts"]) & set(fb["amounts"]))
            if fa["amounts"][key_] != fb["amounts"][key_]]
        shifted = bool(moved)
        lead = [a, b, [("; ".join(moved), FLAG)] if moved
                else [("same", GOOD)]]
        step = []
        for mark in _order(set(fa["met"]) | set(fb["met"])):
            cells = []
            if chaos_estimate.is_invasion(mark):
                cell, hit = _rate_moved(
                    (fa["met_runs"][mark], fa["runs"]),
                    (fb["met_runs"][mark], fb["runs"]), FEWEST_RUNS)
                cells += ["", "", cell]
                shifted |= hit
            else:
                for spot in FIGHT_SPOTS:
                    pair = ((fa["at"][mark][spot], fa["spots"][spot]),
                            (fb["at"][mark][spot], fb["spots"][spot]))
                    if pair[0][0] or pair[1][0]:
                        cell, hit = _rate_moved(*pair)
                        cells.append(cell)
                        shifted |= hit
                    else:
                        cells.append("")
                cells.append("")
            step.append(lead + [_named(mark)] + cells)
            lead = ["", "", ""]
        if lead[0]:
            step.append(lead)
        out.append((step, shifted))
    return out



def _reference(rows, row):
    """({boss place: amount}, {mark: amount}) to price a lost run's
    `missed` by: its part's bosses as the latest cleared run of that
    season part paid them, and each mark as last paid -- the shipped
    figures where no run has. A run on `HARD` is priced by its like
    alone, and so is any other. Each is taken to the lost run's own nodes
    (`chaos_estimate.amplified`): a shipped figure from base, a run's
    from base at that run's nodes (`base_of`), the `flat` bosses as
    they are."""
    season = "disaster_" + row["season"]
    entry = chaos_estimate.shipped_entry(season)
    nodes = _nodes(row)
    flat = chaos_estimate.flat_places(season)

    def at(amount, was, place=None):
        if place in flat:
            return amount
        return chaos_estimate.amplified(
            chaos_estimate.base_of(amount, was), nodes)

    marks = {mark: at(amount, 0)
             for mark, (amount, _rate) in (entry.get("marks") or {}).items()}
    found = re.match(r"part (\d+)$", row.get("part") or "")
    bosses = {place: at(amount, 0, place)
              for place, amount in (chaos_estimate.shipped_bosses(
                  entry, int(found.group(1))) if found else {}).items()}
    for date in sorted(rows):
        other = rows[date]
        if on_hard(other) != on_hard(row):
            continue
        for _floor, spot, amount, mark in payouts_of(other["payouts"]):
            if mark and spot != "boss":
                marks[mark] = at(amount, _nodes(other))
        if (other is row or other.get("lost")
                or (other["season"], other["part"], other.get("chaos"))
                != (row["season"], row["part"], row.get("chaos"))):
            continue
        places = chaos_estimate.run_places(run_of_row(other))
        table = {places[int(floor)]: at(amount, _nodes(other),
                                        places[int(floor)])
                 for floor, spot, amount, _mark
                 in payouts_of(other["payouts"])
                 if spot == "boss" and floor.isdigit()
                 and places.get(int(floor))}
        if table:
            bosses = table
    return bosses, marks


def _nodes(row):
    """A row's `amplified` nodes as a number, 0 where it says `?`."""
    cell = str(row.get("amplified") or "")
    return int(cell) if cell.isdigit() else 0


def fill_missed(rows):
    """Fill each whole lost run's empty `missed`; flag one filled by
    hand that the loss does not come to. The dates filled, in order."""
    filled = []
    for date in sorted(rows):
        row = rows[date]
        run = run_of_row(row)
        if not run["lost"] or not chaos_estimate.is_full(run):
            continue
        due = chaos_estimate.missed(run, *_reference(rows, row))
        cell = (row.get(MISSED) or "").strip()
        if not cell:
            if due:
                row[MISSED] = str(due)
                filled.append("%s +%d" % (date, due))
        elif missed_of(row) != due:
            print(paint("   ! %s: `missed` says %s; the loss comes to %d"
                        % (date, cell, due), ALARM))
    return filled


def _whole_runs(rows):
    """The rows a rate is counted over, oldest first: whole runs, none
    inside a `chaos_estimate.RATE_EVENTS` window."""
    out = []
    for date in sorted(rows):
        row = rows[date]
        when = datetime.datetime.strptime(date, "%Y-%m-%d %H:%M").replace(
            tzinfo=datetime.UTC).timestamp()
        # A partial run's fights are not all known, so neither are its
        # marks (`chaos_estimate.is_partial`).
        if (chaos_estimate.is_full(run_of_row(row))
                and "partial" not in (row.get("gaps") or "")
                and not chaos_estimate.in_rate_event(when)):
            out.append(row)
    return out


def _log_likelihood(k, n):
    """Of k marked fights in n, at their own rate."""
    if k <= 0 or k >= n:
        return 0.0
    p = k / n
    return k * math.log(p) + (n - k) * math.log(1 - p)


def _best_split(ks, ns):
    """(what the best before-and-after split gains in log-likelihood
    over one rate throughout, where it falls), with `FEWEST_RUNS` a
    side; (0.0, None) where no split gains."""
    total_k, total_n = sum(ks), sum(ns)
    whole = _log_likelihood(total_k, total_n)
    best, at, k_left, n_left = 0.0, None, 0, 0
    for i in range(1, len(ks)):
        k_left += ks[i - 1]
        n_left += ns[i - 1]
        if min(i, len(ks) - i) < FEWEST_RUNS:
            continue
        gain = (_log_likelihood(k_left, n_left)
                + _log_likelihood(total_k - k_left, total_n - n_left)
                - whole)
        if gain > best:
            best, at = gain, i
    return best, at


def split_test(ks, ns, rng):
    """(where the best split falls, the share of shuffled orders that
    split as well), or (None, None) where there is no split to test."""
    gain, at = _best_split(ks, ns)
    if at is None:
        return None, None
    pairs = list(zip(ks, ns, strict=True))
    beaten = 0
    for _ in range(SHIFT_TRIALS):
        rng.shuffle(pairs)
        if _best_split([k for k, _n in pairs],
                       [n for _k, n in pairs])[0] >= gain:
            beaten += 1
    return at, (beaten + 1) / (SHIFT_TRIALS + 1)


def shifts(ks, ns, rng, offset=0):
    """[(index, p)] for every shift in a rate over runs in order: the
    best split where it holds, then each side searched again."""
    at, p = split_test(ks, ns, rng)
    if at is None or p >= SHIFT_ALPHA:
        return []
    return (shifts(ks[:at], ns[:at], rng, offset) + [(offset + at, p)]
            + shifts(ks[at:], ns[at:], rng, offset + at))


def _met_in(runs):
    """{mark: the Chaoses it has been met in}, over `runs`
    (`identities`)."""
    out = collections.defaultdict(set)
    for row in runs:
        for key in counts_of(row.get("marked")):
            for mark in identities(key):
                out[mark].add(row["chaos"])
    return out


def _map_name(row):
    """A row's map: its Chaos and the special options it was given."""
    return ", ".join(cell for cell in (row["chaos"], row.get("special"))
                     if cell)


def _setting(row):
    """A row's map and how it was played, as the tables group them."""
    return "%s, %s" % (_map_name(row), row["mode"])


# A season's Effect by the Zero System special option that carries it:
# `v1_05` is season 1's, and each season's the next
# (`chaos_estimate.ZERO_SPECIALS`).
EFFECT_SEASONS = {"zero_orb_special_v1_%02d" % (n + 4): "s%02d" % n
                  for n in range(1, len(chaos_estimate.ZERO_SPECIALS) - 3)}


def effect_season(row):
    """The season whose Effect shapes a row's map: its Chaos's own, for
    a run of a season's Chaos through the Galactic Disaster; else the
    season of the Effect among its special options; else, for a season's
    Chaos with none, its own season's; `no Effect` for a base-game Chaos
    with none. **The Effect is what makes a season's map** -- its
    warps, its hidden areas, its Center of Elites -- so it, not the
    season a run was played in, is what pools runs alike."""
    named = {}
    for special, season in EFFECT_SEASONS.items():
        # The client gives season 6's Effect season 2's name, with no
        # codex offering it yet: the name is the earlier season's.
        named.setdefault(chaos_estimate.zero_special_name(special), season)
    for special in (row.get("special") or "").split("+"):
        if special in named:
            return named[special]
    own = short(CHAOS_SEASONS.get(row.get("chaos")))
    return own or "no Effect"


# **How the rate tables pool runs, strictest first.** Few runs share
# every setting, so each rate is read over several pools: the runs of
# one map played one way, of one map, of maps shaped by the same
# season's Effect (`effect_season`), and of every map. A strict pool is
# free of what the others mix in -- another map's mix of fights, a
# mode's choice of path -- and a loose one has the runs to say
# something; where the two agree, the mixing did no harm. A pool needs
# FEWEST_POOL_RUNS whole runs to be shown, but for the Effect and the
# whole, and one holding the same runs as a stricter one is not shown
# again.
POOLS = (("map, mode", _setting), ("map", _map_name),
         ("Effect", lambda row: "%s Effect" % effect_season(row)
          if effect_season(row) != "no Effect" else "no Effect"),
         ("all", lambda row: "every map"))
FEWEST_POOL_RUNS = 3


def pooled(runs, tiers=POOLS, fewest=FEWEST_POOL_RUNS):
    """[(tier, label, rows)]: `runs` grouped at each of `tiers`,
    strictest first (`POOLS`)."""
    out, seen = [], set()
    for tier, key in tiers:
        groups = collections.defaultdict(list)
        for row in runs:
            groups[key(row)].append(row)
        for label, members in sorted(groups.items()):
            dates = frozenset(row["date"] for row in members)
            if dates in seen or (tier not in ("Effect", "all")
                                 and len(members) < fewest):
                continue
            seen.add(dates)
            out.append((tier, label, members))
    return out


# **The report pools by default, `--full` shows every row.** Pooled,
# the rate tables show each Effect's pool and every map's, and a single
# map, or map played one way, only where its rate differs from the rest
# of its Effect's pool -- an `exception`, in red; "What pays" gives a
# part one row unless a version step in it shifts; the ELITE_ADD tables
# put every level on one `with` row; the other Chaos tables give each
# season's offseason and the preseason one row unless a Chaos breaks
# its pattern. `main` sets this off the command line.
FULL = False
# `--ship`: write the newest season's figures into SHIPPED (`ship_figures`).
SHIP = False
FINER = ("map, mode", "map")


def pools_shown(runs, measure, fewest, tiers=POOLS):
    """[(tier, label, rows, exception)]: what a rate table shows of
    `runs` pooled at `tiers` (`pooled`). With `FULL`, every pool. Else
    the coarse pools, each finer one only where `measure(rows)` -- (met,
    out of) -- differs from the rest of its Effect's pool
    (`_rate_moved`, `fewest` a side), those first."""
    if FULL:
        return [(tier, label, members, False)
                for tier, label, members in pooled(runs, tiers)]
    coarse = [(tier, key) for tier, key in tiers if tier not in FINER]
    effect = dict(POOLS)["Effect"]
    by_effect = collections.defaultdict(list)
    for row in runs:
        by_effect[effect(row)].append(row)
    odd, seen = [], set()
    for tier, key in tiers:
        if tier not in FINER:
            continue
        groups = collections.defaultdict(list)
        for row in runs:
            groups[key(row)].append(row)
        for label, members in sorted(groups.items()):
            inside = frozenset(row["date"] for row in members)
            if len(members) < FEWEST_POOL_RUNS or inside in seen:
                continue
            rest = [row for row in by_effect[effect(members[0])]
                    if row["date"] not in inside]
            if rest and _rate_moved(measure(members), measure(rest),
                                    fewest)[1]:
                seen.add(inside)
                odd.append((tier, label, members, True))
    return odd + [(tier, label, members, False)
                  for tier, label, members in pooled(runs, coarse)]


def _tier_cell(tier, exception):
    """A pool's tier as a cell: an exception's in red."""
    return [("exception: " + tier, ALARM)] if exception else tier


def _shift_cell(ks, ns, among, per):
    """The shift test's verdict on one rate over runs in order
    (`shifts`), as a cell."""
    found = shifts(ks, ns, random.Random(0))
    if found:
        edges = [0] + [at for at, _p in found] + [len(ks)]
        return [("shifted: " + ", ".join(
            "%.3f %s from %s" % (sum(ks[a:b]) / max(1, sum(ns[a:b])), per,
                                 among[a]["date"][:10])
            for a, b in itertools.pairwise(edges))
            + " (p %s)" % ", ".join("%.3f" % p for _at, p in found), FLAG)]
    _at, p = split_test(ks, ns, random.Random(0))
    return [("none (p %.2f)" % p, GOOD)] if p is not None \
        else [("too few runs", QUIET)]


def _rate_series(members, mark, over, invasion):
    """(what each run of `members` met of `mark`, what it is counted
    over), as `shifts` reads them; Senectus by the run, met or not."""
    ks, ns = [], []
    for row in members:
        held = sum(n for key, n in counts_of(row.get("marked")).items()
                   if mark in identities(key))
        fought = counts_of(row.get("fought"))
        ks.append(min(1, held) if invasion else held)
        ns.append(1 if invasion else sum(fought.get(spot, 0)
                                         for spot in over))
    return ks, ns


def live_season(parts, now):
    """The season whose first part opened last by `now`, of `parts`
    (`season_parts`), or None."""
    opened = [(starts[0], season) for season, starts in parts.items()
              if starts and starts[0] <= now]
    return max(opened)[1] if opened else None


def live_shifts(rows, season):
    """A line for each mark whose rate shifted inside `season`, over its
    own Chaos's whole runs: the one finding of the rate tables that asks
    for something, since an event that raised a rate wants its window in
    `chaos_estimate.RATE_EVENTS` before the season's figures ship. A
    past season's shift ships nothing any more, and one between seasons
    is in the new season's figures already."""
    runs = [row for row in _whole_runs(rows)
            if current(row) and "disaster_" + row["season"] == season
            and row["part"] != "preseason"]
    met_on = spots_met(runs)
    out = []
    for mark in _order(_met_in(runs)):
        invasion = chaos_estimate.is_invasion(mark)
        among = [row for row in runs if not (invasion and raise_of(row))]
        ks, ns = _rate_series(among, mark, counted_over(mark, met_on),
                              invasion)
        out += ["%s: %s's rate shifted on %s: if an event moved it, add the "
                "event's window to chaos_estimate.RATE_EVENTS"
                % (season, _named(mark), among[at]["date"][:10])
                for at, _p in shifts(ks, ns, random.Random(0))]
    return out


def rate_shifts(rows):
    """Print each mark's rate over the whole runs of every Chaos it has
    been met in, pooled from one map up to every season (`POOLS`): over
    what it is counted over (`counted_over`), a run, on each kind of
    ordinary fight, and any shift in it over time. Senectus, met once a
    run at most, is counted and tested run by run, met or not; a raised
    run is `invasion_rates`' alone."""
    runs = _whole_runs(rows)
    met_in = _met_in(runs)
    met_on = spots_met(runs)
    heading("Mark rates over %d whole run(s)%s, of the Chaoses each mark "
            "has been met in, pooled from one map to every season" % (
                len(runs), "" if len(runs) == len(rows)
                else " (%d left out)" % (len(rows) - len(runs))))
    table = []
    for mark in _order(met_in):
        invasion = chaos_estimate.is_invasion(mark)
        over = counted_over(mark, met_on)
        among = [row for row in runs if row["chaos"] in met_in[mark]
                 and not (invasion and raise_of(row))]
        name = _named(mark)

        def measure(members, mark=mark):
            return over_of(_group_facts(members), mark, met_on)

        for tier, label, members, odd in pools_shown(
                among, measure, FEWEST_RUNS if invasion else FEWEST_FIGHTS,
                POOLS[1:]):
            facts = _group_facts(members)
            met, out_of = over_of(facts, mark, met_on)
            ks, ns = _rate_series(members, mark, over, invasion)
            spots = []
            for spot in FIGHT_SPOTS:
                k, n = facts["at"][mark][spot], facts["spots"][spot]
                spots.append(_count(k, n) + [(" %.3f" % (k / n), None)]
                             if n and k else "")
            table.append([name, _tier_cell(tier, odd), label,
                          str(len(members)),
                          _count(met, out_of) + [(" " + unit(over)[2:] + "s",
                                                  None)],
                          "%.3f" % (met / max(1, out_of)),
                          "%.2f" % (facts["met"][mark] / len(members)),
                          _count(facts["met_runs"][mark], len(members))]
                         + spots + [_shift_cell(ks, ns, members,
                                                unit(over))])
            name = ""
    grid(table, head=["mark", "pool", "", "runs", "met / over", "rate",
                      "a run", "runs met", "on battles", "on Elites",
                      "shift over time"])
    penalty_mix(runs)
    map_mix(runs)
    invasion_rates(runs)


def invasion_rates(runs):
    """Print, pooled from one map played one way up to every season
    (`POOLS`), how often a whole run met Senectus, and what the client's
    rule makes of it (`chaos_estimate.invasion_chance`): the checks a
    run gets, fitted to every run at its own raise, and a run's chance
    at no raise and at each Danger Intuition step; and any shift over
    time, run by run. A pool of several maps fits one count of checks
    to their mix. A run that kept no partners counts as raising
    nothing, and is flagged where the game had the passives by then.
    Raised runs meeting Senectus more or less often than the rule says,
    over enough runs, is the rule being wrong, and is for the doc
    first."""
    unknown = [row["date"] for row in runs if raise_of(row) is None
               and chaos_estimate.had_passives({"client": row.get("client")})]
    if not runs:
        return
    steps = sorted({value for passives in
                    game_client.known_exploration_effects().values()
                    for effect, values in passives
                    if effect == chaos_estimate.INVASION_EFFECT
                    for _at, value in values})
    raised = any(raise_of(row) for row in runs)

    def pct(value):
        return "+%g%%" % round(value * 100 / chaos_estimate.INVASION_BASE, 2)

    heading("Senectus a whole run, one at most "
            "(`chaos_estimate.invasion_chance`)")
    if unknown:
        print(paint("   played with Exploration Passives but no partners "
                    "kept, counted as no raise: %s" % ", ".join(unknown),
                    QUIET))
    table = []

    def measure(members):
        return sum(1 for row in members if met_of(row)), len(members)

    for tier, label, members, odd in pools_shown(runs, measure,
                                                 FEWEST_RUNS):
        held = [(met_of(row), raise_of(row) or 0.0) for row in members]
        met = sum(1 for hit, _value in held if hit)
        row = [_tier_cell(tier, odd), label, str(len(members)),
               _count(met, len(members))]
        if raised:
            row.append("; ".join("%s %d/%d" % (
                pct(value) if value else "none",
                sum(1 for hit, v in held if hit and v == value),
                sum(1 for _hit, v in held if v == value))
                for value in sorted({v for _hit, v in held})))
        if 0 < met < len(held):
            checks = chaos_estimate.invasion_fit(held)
            row.append("%.1f" % checks)
            row += ["%.2f" % chaos_estimate.invasion_chance(checks, value)
                    for value in [0.0] + steps]
        else:
            row += [[("every run met one" if met else "none met", QUIET)]]
            row += [""] * (len(steps) + 1)
        row.append(_shift_cell([1 if hit else 0 for hit, _v in held],
                               [1] * len(held), members, "a run"))
        table.append(row)
    grid(table, head=["pool", "", "runs", "met",
                      *(["by raise"] if raised else []), "checks",
                      "no raise", *map(pct, steps), "shift over time"])


# ELITE_ADD's levels by the penalty id a run rolls, as the Elite spaces
# each adds to the map: the client's `zero_system_eff` rows, `opt_1`.
ELITE_ADD_SPACES = {"p005": 2, "p006": 4, "p007": 6, "p008": 8}
# The spot types the map and route tables count, in their order.
SPOT_KINDS = ("battle", "elite", "unknown", "safety", "supply", "boss")


def _level(row, group="ELITE_ADD"):
    """A row's rolled `group` level as the tables write it: `none`,
    `p008 (+8)`; None for a row filed before runs kept their effects."""
    rolled = rolled_counts(row.get("rolled"))
    if rolled is None:
        return None
    level = rolled.get(group)
    if level is None:
        return "none"
    return "%s (+%s)" % (level, ELITE_ADD_SPACES.get(level, "?"))


def _level_shown(level):
    """A level as a table groups it: each apart with `FULL`, else every
    one but `none` on one `with` row."""
    return level if FULL or level == "none" else "with"


def _level_label(shown, levels):
    """A grouped level's cell: `with` names the levels it holds."""
    if shown != "with":
        return shown
    return "with: " + ", ".join(sorted(level.split()[0] for level in levels))


def penalty_mix(runs, group="ELITE_ADD"):
    """Print the spots a whole run entered at each level of a rolled
    `group` penalty and without it -- fights and the rest -- for each
    map and mode that has runs at more than one: what the penalty does
    to the route, which is what moves a mark met on one kind of fight.
    A map and a mode's choice of path set a run's route too, so runs are
    only compared among their own. What it does to the map is
    `map_mix`'s."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    held = collections.defaultdict(set)
    for row in runs:
        level = _level(row, group)
        if level is not None and row.get("route") not in (None, "", "?"):
            by[_setting(row)][_level_shown(level)].append(
                counts_of(row["route"]))
            held[(_setting(row), _level_shown(level))].add(level)
    compared = {key: levels for key, levels in by.items() if len(levels) > 1}
    if not compared:
        return
    heading("Spots a whole run entered, by the %s level rolled (the Elite "
            "spaces it adds)" % group)
    table = []
    for key, levels in sorted(compared.items()):
        shown = key
        for level in sorted(levels, key=lambda lv: (lv != "none", lv)):
            route = levels[level]
            table.append([shown, _level_label(level, held[(key, level)]),
                          str(len(route))] + [
                "%.1f" % (sum(r.get(kind, 0) for r in route) / len(route))
                for kind in SPOT_KINDS])
            shown = ""
    grid(table, head=["map, mode", group, "runs"] + list(SPOT_KINDS))


def map_mix(runs, group="ELITE_ADD"):
    """Print each area's whole map, as first sent, by the `group` level
    rolled: the spots of each type, and the share of the ordinary fight
    spots the map marks as a Rare Species -- a rate no route chooses.
    Only a run played by hand is sent its whole map (`map`'s `path`).
    Pooled over every map whose floors end alike, each area apart, then
    each map on its own where it has whole maps at more than one level:
    the areas' maps are drawn by the map list each Chaos names."""
    held, levels_in = [], collections.defaultdict(set)
    for row in runs:
        level = _level(row, group)
        if level is None:
            continue
        for area, area_map in maps_of(row.get("map")).items():
            if not area_map["path"] and area in ("0", "1"):
                held.append((row, _level_shown(level), area, area_map))
                for label in ("every map ending on %s" % _map_end(row),
                              _map_name(row)):
                    levels_in[(label, area, _level_shown(level))].add(level)
    if not held:
        return
    heading("Whole maps as first sent (runs played by hand), by the %s "
            "level rolled" % group)
    groups = collections.defaultdict(list)
    for row, level, area, area_map in held:
        groups[("every map ending on %s" % _map_end(row), area,
                level)].append(area_map)
    per_map = collections.defaultdict(list)
    for row, level, area, area_map in held:
        per_map[(_map_name(row), area, level)].append(area_map)
    levels_of = collections.defaultdict(set)
    for name, area, level in per_map:
        levels_of[(name, area)].add(level)
    for key, maps in per_map.items():
        if len(levels_of[key[:2]]) > 1:
            groups[key] = maps
    table = []
    for (label, area, level), maps in sorted(
            groups.items(), key=lambda item: (not item[0][0].startswith(
                "every"), item[0][0], item[0][1], item[0][2] != "none",
                item[0][2])):
        fights = sum(m["spots"].get(kind, 0) for m in maps
                     for kind in FIGHT_SPOTS)
        marked = sum(m["keyword"].get(kind.upper(), 0)
                     + m["keyword"].get(kind, 0)
                     for m in maps for kind in FIGHT_SPOTS)
        table.append([label, area,
                      _level_label(level, levels_in[(label, area, level)]),
                      str(len(maps))] + [
            "%.1f" % (sum(m["spots"].get(kind, 0) for m in maps) / len(maps))
            for kind in SPOT_KINDS[:-1]]
            + [_count(marked, fights) + [(" %.3f" % (marked / fights), None)]
               if fights else ""])
    grid(table, head=["map", "area", group, "maps"] + list(SPOT_KINDS[:-1])
         + ["Rare Species spots"])



def measured_figures(rows):
    """{season: what `chaos_estimate.SHIPPED` wants of it, at 0 nodes},
    seasons as `disaster_sNN`: each part's bosses as its latest cleared
    run paid them, each mark's amount as last paid, each read back at
    its run's own nodes (`chaos_estimate.base_of`, the season's `flat`
    bosses as paid); each mark per whole run, the break-in marks' at no
    Invasion raise (`chaos_estimate.base_rates`); `nodes` the client's
    tree, every node of each part, as the maintainer buys them all
    within a season's first days. Beside them, `whole` the season's own
    whole runs and `most` the most nodes a part's runs had. The runs on
    `HARD` are left out, which pays more a boss
    (`chaos_estimate.is_measured`).

    **A season short of `chaos_estimate.UNSHIPPED_RATE_RUNS` whole runs
    has its mark rates made up to that many with the newest of the
    seasons before it** (`borrowed`, how many): a couple of runs that
    met three Rare Species each would otherwise ship as the rate. The
    count is the estimate's own for when one season's runs outweigh
    another's rates."""
    by_season = collections.defaultdict(dict)
    for date, row in rows.items():
        if row["season"] != "?" and not on_hard(row):
            by_season[row["season"]][date] = row
    out = {}
    earlier, paid = [], {}
    for season in sorted(by_season):
        members = by_season[season]
        flat = chaos_estimate.flat_places("disaster_" + season)
        # A mark the season has not met is paid as the one before paid
        # it: a borrowed run may have met one.
        bosses, amounts, most = {}, dict(paid), {}
        for date in sorted(members):
            row = members[date]
            nodes = _nodes(row)
            for _floor, spot, amount, mark in payouts_of(row["payouts"]):
                if mark and spot != "boss":
                    amounts[mark] = chaos_estimate.base_of(amount, nodes)
            found = re.match(r"part (\d+)$", row["part"] or "")
            places = chaos_estimate.run_places(run_of_row(row))
            table = {places[int(floor)]: amount
                     if places[int(floor)] in flat
                     else chaos_estimate.base_of(amount, nodes)
                     for floor, spot, amount, _mark
                     in payouts_of(row["payouts"])
                     if spot == "boss" and floor.isdigit()
                     and places.get(int(floor))}
            if found:
                part = int(found.group(1))
                most[part] = max(most.get(part, 0), nodes)
                if table and not row.get("lost"):
                    bosses[part] = table
        whole = _whole_runs(members)
        short = chaos_estimate.UNSHIPPED_RATE_RUNS - len(whole)
        borrowed = earlier[-short:] if short > 0 else []
        counted = collections.Counter()
        for row in borrowed + whole:
            for key, n in counts_of(row.get("marked")).items():
                counted[key] += n
        over = len(borrowed) + len(whole)
        # The break-in marks at no Invasion raise, as SHIPPED keeps them.
        rates = chaos_estimate.base_rates(
            {mark: counted[mark] / over for mark in counted},
            [(met_of(row), raise_of(row) or 0.0)
             for row in borrowed + whole]) if over else {}
        marks = {mark: (amounts.get(mark, 0), round(rates.get(mark, 0), 2))
                 for mark in sorted(set(amounts) | set(counted))}
        earlier, paid = earlier + whole, amounts
        tree = game_client.known_season_nodes().get("disaster_" + season)
        out["disaster_" + season] = {
            "bosses": dict(sorted(bosses.items())),
            "flat": tuple(sorted(flat)), "nodes": tuple(tree or ()),
            "marks": marks, "whole": len(whole), "borrowed": len(borrowed),
            "most": dict(sorted(most.items()))}
    return out


def _rate_runs(got):
    """What a season's mark rates are counted over, in words."""
    said = "%d whole run(s)" % got["whole"]
    if got.get("borrowed"):
        said += ", the mark rates made up with %d of the season before" \
            % got["borrowed"]
    return said


def shipped_figures(figures):
    """Print `measured_figures`' beside what ships: a line is green
    where it says what is shipped, yellow, with what is, where it
    differs."""
    heading("The Checklist's built-in figures, as these runs measure them, "
            "for chaos_estimate.SHIPPED (`--ship` writes the newest "
            "season's): green where they match what ships, yellow where "
            "they differ (what ships after `# shipped:`)")
    for season, got in figures.items():
        shipped = chaos_estimate.SHIPPED.get(season) or {}

        def line(key, value, note=""):
            same = shipped.get(key) == value  # noqa: B023 -- called within this iteration
            text = '           "%s": %s,%s' % (key, value, note)
            if not same:
                text += "  # shipped: %s" % (shipped.get(key),)  # noqa: B023 -- called within this iteration
            print(paint(text, GOOD if same else FLAG))

        print('       "%s": {' % season)
        line("bosses", got["bosses"])
        line("flat", got["flat"])
        line("nodes", got["nodes"], "  # the client's tree; runs had "
             "at most %s" % got["most"])
        line("marks", got["marks"], "  # %s" % _rate_runs(got))
        print('       },')


# `chaos_estimate.SHIPPED`'s entries `--ship` writes, each between this
# tag's markers (`marked_block`). A season with no entry gets one, with
# its markers, at the end of the table; an entry without markers is the
# maintainer's and is left alone.
SHIP_TAG = "chaos-runs"
ESTIMATE = ROOT / "Vribbels" / "chaos_estimate.py"
TABLE_OPENS = "SHIPPED = {"


def shipped_entry(season, got):
    """`SHIPPED`'s entry for `season` from `measured_figures`' `got`,
    as source lines at the table's indent."""
    missing = [p for p in range(1, len(got["nodes"]) + 1)
               if p not in got["bosses"]]
    note = "    # Written by docs/chaos_runs.py --ship over %s" \
        % _rate_runs(got)
    if missing:
        note += ("; part%s %s never captured: the program borrows a "
                 "neighbour's" % ("s" if len(missing) > 1 else "",
                                  ", ".join(map(str, missing))))
    nodes = ", ".join(map(str, got["nodes"]))
    lines = [note + ".",
             '    "%s": {' % season,
             '        "bosses": {%s},' % ", ".join(
                 "%d: {%s}" % (part, ", ".join(
                     "%d: %d" % (place, amount)
                     for place, amount in sorted(table.items())))
                 for part, table in sorted(got["bosses"].items())),
             '        "flat": (%s),' % "".join(
                 "%d, " % place for place in got["flat"]).rstrip(" "),
             '        "nodes": (%s),' % (nodes + ("," if len(got["nodes"]) == 1
                                                  else "")),
             '        "marks": {']
    lines += ['            "%s": (%d, %s),' % (mark, amount, rate)
              for mark, (amount, rate) in sorted(got["marks"].items())]
    return lines + ["        },", "    },"]


def ship_figures(figures, text):
    """(`chaos_estimate.py`'s `text` with the newest season's entry
    written, what to say): the text unchanged, and why, where there is
    nothing fit to write -- no cleared run of a part, no whole run to
    count the marks over, or no node tree."""
    import marked_block
    if not figures:
        return text, "nothing shipped: no run of a season was read"
    season = max(figures)
    got = figures[season]
    if not got["bosses"] or not got["whole"] or not got["nodes"]:
        return text, ("%s not shipped: it needs a cleared run of a part, a "
                      "whole run and the client's node tree" % season)
    body = shipped_entry(season, got)
    new = marked_block.replace(text, SHIP_TAG, season, body)
    if new is None:
        if season in chaos_estimate.SHIPPED:
            return text, ("! %s not shipped: its SHIPPED entry is the "
                          "maintainer's, without `%s` markers"
                          % (season, SHIP_TAG))
        if TABLE_OPENS not in text:
            return text, "! nothing shipped: no SHIPPED table found"
        head, tail = text.split(TABLE_OPENS, 1)
        # The table's own closing brace is the first at column 0.
        new = head + TABLE_OPENS + marked_block.insert(
            tail, SHIP_TAG, season, body, r"^}", "    ")
    if new == text:
        return text, "%s: SHIPPED already says what the runs measure" % season
    return new, "%s: SHIPPED written over %s" % (season, _rate_runs(got))


def period_of(row):
    """When a run of another Chaos was played, as its pay goes:
    `preseason`, when nothing pays the season's currency yet, the shop
    not being open; else the season's offseason, `offseason s04`."""
    if row.get("part") == "preseason":
        return "preseason"
    return "offseason %s" % row["season"]


def others_table(others, met_on):
    """Print every Chaos other than the season's own: what it paid at 0
    nodes, and how often each mark was met over what it is counted over
    (`over_of`). By when it was played (`period_of`), the Chaoses whose
    pay keeps the period's pattern share one row, their marks counted
    together; one that breaks it is an `exception`, in red, on a row of
    its own. The pattern is each boss's most common pay among them, its
    absence counting as one, and each mark's most common pay among those
    that met it: whether a run met a mark at all is chance, not pay.
    With `FULL`, every Chaos, door, special option and mode on a row of
    its own."""
    groups = collections.defaultdict(list)
    for rows in others.values():
        for row in rows:
            groups[(period_of(row), row["chaos"], row.get("door") or "",
                    row.get("special") or "", row["mode"])].append(row)
    facts = {key: _group_facts(members) for key, members in groups.items()}

    def pay(held, key):
        amounts = held["amounts"].get(key)
        return tuple(sorted(amounts)) if amounts else None

    pattern = {}
    for period in {key[0] for key in groups}:
        inside = [facts[key] for key in groups if key[0] == period]
        every = {key for held in inside for key in held["amounts"]}
        pattern[period] = {}
        for key in every:
            seen = collections.Counter(
                pay(held, key) for held in inside
                if key.startswith("boss") or pay(held, key))
            pattern[period][key] = seen.most_common(1)[0][0]

    def keeps(key):
        held, want = facts[key], pattern[key[0]]
        return all(pay(held, item) == amounts for item, amounts in want.items()
                   if item.startswith("boss") or pay(held, item))

    def line(cells, members, held, colour=None):
        pays = []
        for key in _order(held["amounts"]):
            pays += [("%s " % _named(key), None)] \
                + _amounts(held["amounts"][key]) + [("  ", None)]
        met = []
        met_in = _met_in(members)
        for mark in _order(held["met"]):
            # Over the runs of the Chaoses that met it, as the rates
            # table counts: a pooled row holds maps it cannot be on.
            k, n = over_of(_group_facts([
                row for row in members if row["chaos"] in met_in[mark]]),
                mark, met_on)
            met += [("%s " % _named(mark), None)] + _count(k, n) \
                + [(" %s  " % unit(counted_over(mark, met_on)), None)]
        first = [(cells[0], colour)] if colour else cells[0]
        return [first] + list(cells[1:]) + [
            str(len(members)), pays or [("nothing", QUIET)],
            met or [("none", QUIET)]]

    heading("Other Chaos, left out of everything above but the mark rates")
    table = []
    odd = [key for key in groups if not FULL and not keeps(key)]
    table += [line(("exception: " + key[0],) + key[1:], groups[key],
                   facts[key], ALARM) for key in sorted(odd)]
    for period in sorted(pattern):
        keys = sorted(key for key in groups
                      if key[0] == period and key not in odd)
        if FULL:
            table += [line(key, groups[key], facts[key]) for key in keys]
            continue
        members = [row for key in keys for row in groups[key]]
        if members:
            maps = sorted({key[1] for key in keys})
            table.append(line((period, "%d Chaos" % len(maps), "", "", ""),
                              members, _group_facts(members)))
    grid(table, head=["played", "Chaos", "door", "special", "mode", "runs",
                      "pays, at 0 nodes", "marks met"])



def main():
    global FULL, OUT, DATA, SHIP
    args = sys.argv[1:]
    FULL = "--full" in args
    SHIP = "--ship" in args
    full = "--all" in args
    for flag in ("--out", "--data"):
        if flag in args:
            at = args.index(flag)
            if at + 1 >= len(args):
                sys.exit("%s needs a path after it" % flag)
            path = (LAUNCHED_IN / args[at + 1]).resolve()
            if flag == "--out":
                OUT = path
            else:
                DATA = str(path)
    header, rows = existing()
    theirs = header[header.index("log") + 1:] if header else []
    if MISSED not in theirs:
        theirs.insert(0, MISSED)
    from_logs = [row["log"] for row in rows.values() if stamp(row["log"])]
    since = "" if full or not from_logs else max(map(stamp, from_logs))
    if since:
        print(paint("Reading Chaos runs from the snapshots, and from "
                    "websocket_debug_%s on (the newest row's log); --all "
                    "reads every log." % since, QUIET), flush=True)
    else:
        print(paint("Reading Chaos runs from the snapshots and every log, "
                    "loose and archived.", QUIET), flush=True)

    held, newest = snapshots()
    parts = season_parts(newest)
    # By the second each run cleared: a run a snapshot and a log both
    # hold is one run, and the log, read second, names it.
    found = {run["closed"]: (run, name) for name, run in held}
    seen = 0
    # **One folder for every log, in order**, each through a fresh addon
    # as a restart does: a run one capture leaves open is taken up by
    # the next from what the first kept there (`Addon._resume_chaos`).
    work = Path(tempfile.mkdtemp(prefix="chaos_"))
    try:
        filed = set()
        for name, lines in logs(since):
            seen += 1
            got = [run for run in runs_in(lines, fresh_addon(work))
                   if run.get("closed") not in filed]
            filed.update(run.get("closed") for run in got)
            print(paint("   %s: %d run(s)" % (name, len(got)), QUIET),
                  flush=True)
            for run in got:
                found[run["closed"]] = (run, name)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    kept = merge(rows, found.values(), parts, theirs, full)
    new = len({row_of(run, s, parts)["date"] for run, s in found.values()}
              - set(rows))
    filled = fill_missed(kept)

    spots = {c for row in kept.values() for c in row
             if c.startswith(SPOT_COLUMN)}
    header = OWNED + sorted(spots) + ["log"] + theirs
    lines = ["\t".join(header)]
    for date in sorted(kept):
        lines.append("\t".join(kept[date].get(c, "") for c in header))
    # LF, as git keeps it: a plain write_text writes CRLF on Windows.
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    print(paint("%d snapshot run(s), %d log(s) read, %d new run(s), %d "
                "row(s) -> %s" % (len(held), seen, new, len(kept),
                                  OUT), GOOD))
    if filled:
        print("   filled `missed` for whole lost runs: %s" % ", ".join(filled))
    if any(row["season"] == "?" for row in kept.values()):
        print(paint("   ! a run with no season: no standings were read "
                    "before it cleared, and its currency is not in "
                    "CURRENCY", ALARM))
    if not kept:
        return
    own = {date: row for date, row in kept.items() if current(row)}
    by_part = collections.defaultdict(list)
    others = collections.defaultdict(list)
    tally = collections.Counter()
    unplayed = []
    for row in kept.values():
        if not current(row):
            others[(row["chaos"], row.get("door") or "",
                    row.get("special") or "", row["mode"])].append(row)
            continue
        for _key, _spot, amount, _mark, _raw in base_payouts(row) or ():
            tally[amount] += 1
        # A run lost before its last fight paid what it paid, not what a
        # run pays (`chaos_estimate.is_full`).
        if not chaos_estimate.is_full(run_of_row(row)):
            unplayed.append(row["date"])
            continue
        paid = base_payouts(row, recovered=True)
        nodes = _nodes(row)
        by_part["%s %s" % (row["season"], row["part"])].append((
            int(row["total"] or 0) + missed_of(row),
            None if paid is None else sum(amount for _k, _s, amount, _m, _r
                                          in paid)
            + chaos_estimate.base_of(missed_of(row), nodes)))

    # What a run of the season's own Chaos pays played through, by part
    # and by season, at 0 nodes and as paid. The estimate is built from
    # its parts instead -- `shipped_figures`.
    by_season = collections.defaultdict(list)
    for part, got in by_part.items():
        by_season[part.split()[0] + " whole"].extend(got)
    groups = sorted(by_part.items()) + sorted(by_season.items())
    if by_part:
        groups.append(("all", [pair for got in by_part.values()
                               for pair in got]))
    heading("What a run of the season's own Chaos pays, played through "
            "(with `missed`)")
    table = []
    for label, got in groups:
        base = [b for _paid, b in got if b is not None]
        table.append([label, str(len(got))]
                     + ([_amounts([round(sum(base) / len(base))]),
                         _amounts([round(min(base))]),
                         _amounts([round(max(base))])] if base
                        else ["", "", ""])
                     + [str(round(sum(p for p, _b in got) / len(got)))])
    grid(table, head=["part", "runs", "mean", "min", "max",
                      "as paid, mean"])
    if unplayed:
        print(paint("   left out, lost before their last fight: %s"
                    % ", ".join(sorted(unplayed)), QUIET))
    print("   each payout at 0 nodes, and how often: " + "  ".join(
        paint(_number(value), AMOUNT) + paint(" x%d" % n, COUNT)
        for value, n in sorted(tally.items())))
    report(own)
    bosses_table(kept)
    rate_shifts(kept)
    for line in live_shifts(kept, live_season(parts, time.time())):
        print(paint("   ! " + line, ALARM))
    figures = measured_figures(own)
    shipped_figures(figures)
    if SHIP:
        text = ESTIMATE.read_text(encoding="utf-8")
        new, said = ship_figures(figures, text)
        if new != text:
            ESTIMATE.write_text(new, encoding="utf-8", newline="\n")
        print(paint("   " + said, GOOD if new != text else
                    ALARM if said.startswith("!") else QUIET))
    if others:
        others_table(others, spots_met(kept.values()))


if __name__ == "__main__":
    main()
