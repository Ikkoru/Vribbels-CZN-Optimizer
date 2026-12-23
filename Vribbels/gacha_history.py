"""Gacha History: every pull the game has listed, kept after the game
stops listing it.

**The game keeps about half a year.** Its Rescue records page through
each banner family's pulls newest first, and anything older is gone for
good -- so a longer history exists only if someone read it while it was
still there. This module holds what was read, merges what was imported,
and works out how lucky it all was.

Two files under `snapshots/gacha_history/`, each with ONE writer:

* `captured.json` -- the capture addon's. The game's own records, kept
  in the wire's shape and keyed by the `id` the game gives each one,
  with the banners' rates, the pity counters and when each banner's
  list was last read. Beside them, the pulls the capture saw made,
  each kept until its record comes in, and how far back each read of
  the records reached.
* `imported.json` -- the Import button's: batches read out of another
  program's export, or out of an earlier export of this one.

One writer per file is what makes an import safe mid-capture: neither
process can write over what the other just wrote. Both write through
`write_verified`'s checked copy and keep the previous file as
`<name>.bak`; the addon's copy of that procedure is in
`capture/addon.py` and `checks/check_gacha_history.py` drives both.

A subfolder rather than the snapshots folder itself, because that
folder is the one a user empties -- and `capture/archive.py` only ever
sweeps its top level.
"""

import json
import math
import operator
import os
import re
import time
from datetime import datetime, UTC
from pathlib import Path


FOLDER = "gacha_history"
CAPTURED = "captured.json"
IMPORTED = "imported.json"

# Appended to the WHOLE name, so the backup of `captured.json` is
# `captured.json.bak` and still says what it is a backup of.
BACKUP = ".bak"
TEMP = ".tmp"

# What each file says it is, so an import can tell this program's own
# files from anyone else's.
STORE_KIND = "vribbels gacha history"
IMPORT_KIND = "vribbels gacha history import"
EXPORT_KIND = "vribbels gacha history export"
VERSION = 1

# A held destination refuses a rename on Windows -- the app reading the
# file, an indexer, an antivirus. Transient, so retried.
REPLACE_TRIES = 5
REPLACE_WAIT = 0.2

# About how long the game goes on listing a pull. A pity record stamped
# longer ago than this names pulls that reading the game again cannot
# bring back, so its stamp never calls a pool behind.
GAME_KEEPS_DAYS = 183

# How far the pity record's `updateAt` may run past the newest pull this
# history holds before it counts as a pull the history is missing, on
# the pulls that move it at all. The record is stamped a second or so
# after the batch it counts.
BEHIND_SLACK = 10

# How many Rescue records reads `captured.json`'s `reach` keeps, newest
# last: what `reach_gaps` judges a read against is the reads after it.
REACH_KEEP = 200

# How long ago a behind pool's records may have been read before it is
# urgent. Its missing pulls were made since that read, so the oldest may
# be this old already -- past halfway to `GAME_KEEPS_DAYS`.
URGENT_AFTER_DAYS = 90


# --------------------------------------------------------------- pools

# **Pulls are grouped by the pity counter they advance, not by banner.**
# The Probabilities notices put every banner in a category and say one
# category shares one 5-star counter, and the in-game records group the
# same way: asking for the history of `gacha_pickup_combatant_30117`
# returns every Combatant rate-up's pulls.
#
# A pickup banner names its unit in its own id, and a rerun appends a
# suffix -- `gacha_pickup_combatant_1052_1`. **A rerun is a category of
# its own** ("Normal Combatant Rate-Up") with its own counter, so the
# suffix moves it to another pool rather than being dropped.
PICKUP_ID = re.compile(
    r"^gacha_pickup_(combatant|supporter)_(\d+)((?:_\d+)*)$")

# **A Seasonal Rescue Rate-Up is a rerun on the RELEASE counter**: the
# return of a unit the Normal Rescues never offer -- a Seasonal
# Combatant or Partner -- with the rerun suffix, whose pulls count with
# the Combatant Rate-Ups' (asking for Sereniel's records answered with
# Olga's, Arabella's and every release before). A unit the Normal
# Rescues do offer returns on a Normal Rescue Rate-Up, the rerun
# counter: Narja, Nine.
#
# **So the rates tell them apart**: every banner's rates list the Normal
# Rescues' 5-stars (`general_ssr_*` under `ssr_pool_ids`), and a rerun
# whose unit is not among them is Seasonal. `load` notes the list off
# every rates reply it has, the account's and the game client's
# (`note_general_pool`); before any, the client's own pools say the
# same (`game_client.known_general_units`), and with neither, a rerun
# is a rerun.
GENERAL_POOL_ID = re.compile(r"^general_ssr_[cs]_(\d+)$")
_general_units = None

# The families whose pity record is not named after their banner's id:
# `gacha_general_first_select_1` counts on `gacha_pity_first_select`,
# `gacha_partner_reform_1` on `gacha_pity_partner_reform`. (id prefix,
# pool.)
PREFIX_POOLS = (
    ("gacha_general_first_select", "first_select"),
    ("gacha_partner_reform", "partner_reform"),
)

# And the reruns', which the client's `gacha_list` names
# (`link_gacha_pity_id`): {pool: the record's name past `gacha_pity_`}.
PITY_NAMES = {"pickup_combatant_rerun": "genal_p_combatant",
              "pickup_supporter_rerun": "genal_p_supporter"}

# The game's names for each family, as the Probabilities notices and
# the event notices spell them, in the order the tab lists them.
#
# **The last two guarantee a 5-star within 50 pulls**, which the shared
# schedule below does not describe: the Special Rescue Request is the
# beginner selection, the Partner Special Rescue an event. Neither can be
# opened once over, so their rates are never read and no luck figure is
# drawn for them; should one be, `schedule_matches` refuses it.
POOL_LABELS = {
    "pickup_combatant": "Combatant Rate-Up Rescue",
    "pickup_supporter": "Partner Rate-Up Rescue",
    "pickup_combatant_rerun": "Normal Combatant Rate-Up Rescue",
    "pickup_supporter_rerun": "Normal Partner Rate-Up Rescue",
    "general": "Normal Combatant Rescue",
    "general_supporter": "Normal Partner Rescue",
    "card_factor": "Prism Module Observation",
    "partner_reform": "Partner Special Rescue",
    "first_select": "Special Rescue Request",
}
POOL_ORDER = tuple(POOL_LABELS)

# **The Card Skin Packs are one pool**, every pack's pulls together,
# listed after every Rescue family: no 50/50, and each pull the same
# chance of each rarity, which the game client gives
# (`game_client.known_card_skins`), until the pull that guarantees a
# Super Rare (`GUARANTEE_FROM`). A Super Rare stands where a 5-star
# does, a Rare where a 4-star does. Kept out of the Rescues' figures but
# for the `Overall` ones that say they hold it.
SKIN_POOL = "card_skins"
SKIN_LABEL = "Card Skin Packs"
SKIN_STARS = {"SUPER_RARE": 5, "RARE": 4, "COMMON": 3}
# What a duplicate shows where a Rescue's 5-star shows its 50/50: the
# game turns one into Remnants.
DUPLICATE = "Duplicate"
# When the packs' guarantee began, 2026-12-23 01:00 UTC: a Super Rare on
# the pack's 120th pull at the latest (the client's figure, a pack's
# fourth field). **The count it runs on took in every pull since the
# last Super Rare, from before it too**, so a cycle that ended later had
# the guarantee all along; one that ended earlier had none.
GUARANTEE_FROM = int(datetime(2026, 12, 23, 1, tzinfo=UTC).timestamp())
# The key `luckier_than_across` takes such a pool under: (FLAT, its
# chance a pull), and (FLAT, chance, guarantee) with the guarantee.
FLAT = "flat"


def pool_of(gacha_id):
    """The pity pool a banner's pulls count toward."""
    gacha_id = str(gacha_id or "")
    m = PICKUP_ID.match(gacha_id)
    if m:
        general = _general_units
        if general is None:
            import game_client
            general = game_client.known_general_units()
        seasonal = general is not None and int(m.group(2)) not in general
        rerun = m.group(3) and not seasonal
        return "pickup_%s%s" % (m.group(1), "_rerun" if rerun else "")
    for prefix, pool in PREFIX_POOLS:
        if gacha_id.startswith(prefix):
            return pool
    return gacha_id.removeprefix("gacha_")


def note_general_pool(rates):
    """Remember which 5-stars the Normal Rescues offer, off every entry
    of `rates` ({banner: its rates reply}); forgotten where none lists
    any. See `GENERAL_POOL_ID`."""
    global _general_units
    units = set()
    for entry in (rates or {}).values():
        pools = entry.get("pools") if isinstance(entry, dict) else None
        for pool_id in ((pools or {}).get("ssr_pool_ids") or ()
                        if isinstance(pools, dict) else ()):
            m = GENERAL_POOL_ID.match(str(pool_id))
            if m:
                units.add(int(m.group(1)))
    _general_units = units or None


def featured_of(gacha_id):
    """The rate-up unit a pickup banner names, or None."""
    m = PICKUP_ID.match(str(gacha_id or ""))
    return int(m.group(2)) if m else None


def pool_label(pool):
    """The game's name for a pool; a family nobody has named reads as
    its own id, spaced and capitalised."""
    if pool == SKIN_POOL:
        return SKIN_LABEL
    return POOL_LABELS.get(pool) or pool.replace("_", " ").title()


def skin_wearer(res_id):
    """The combatant a Card Skin is for, by res_id, or None. The tab
    names a skin by it: a skin's own name is twice a unit's length, and
    the combatant and the rarity tell a pack's skins apart."""
    import game_client
    skin = game_client.known_card_skins()[0].get(res_id) or ()
    return skin[2] if len(skin) > 2 else None


def pack_featured(pack):
    """The combatant a Card Skin Pack's Super Rare is for, the pack's
    rate-up, as a Rescue banner's is its featured unit. None where the
    pack is not known, or offers a choice of two: neither a record nor a
    pull's reply says which was chosen."""
    import game_client
    held = game_client.known_card_skins()[1].get(pack) or ()
    return held[2] if len(held) > 2 else None


def pity_record_name(pool):
    """The `gacha_pity_*` record that counts this pool."""
    return "gacha_pity_" + PITY_NAMES.get(pool, pool)


# ------------------------------------------------------- past banners

# **Every rate-up banner, dated, for the pulls whose file lost which
# banner they came from** -- hub-czn's export files every Combatant
# rate-up under one name, so its pulls say neither which unit was
# featured nor whether the banner was a rerun. The game's own records
# name their banner exactly and never need this. (combatant banner,
# partner banner, first day, day it closes.)
#
# **A release banner changes over at 02:00 UTC** -- 11:00 in Korea,
# which is what a banner's own definition states -- on the day one
# closes and the next opens. Every window the captured schedule reaches
# agrees with this list to the day, and `check_gacha_history` holds the
# newest one to it. Where the list leaves a day between two banners, a
# pull on it belongs to neither and stays unknown.
RELEASE_BANNERS = (
    ("gacha_pickup_combatant_1062", "gacha_pickup_supporter_30045",
     "2025-10-22", "2025-11-11"),                   # Haru & Asteria
    ("gacha_pickup_combatant_1057", "gacha_pickup_supporter_30044",
     "2025-11-12", "2025-12-02"),                   # Yuki & Westmacott
    ("gacha_pickup_combatant_1060", "gacha_pickup_supporter_30046",
     "2025-12-03", "2025-12-24"),                   # Chizuru & Itsuku
    ("gacha_pickup_combatant_30075", "gacha_pickup_supporter_30076",
     "2025-12-24", "2026-01-14"),                   # Sereniel & Peko
    ("gacha_pickup_combatant_1052", "gacha_pickup_supporter_20002",
     "2026-01-14", "2026-02-04"),                   # Narja & Gaya
    ("gacha_pickup_combatant_30047", "gacha_pickup_supporter_30091",
     "2026-02-04", "2026-02-25"),                   # Nine & Alcea
    ("gacha_pickup_combatant_30084", "gacha_pickup_supporter_30085",
     "2026-02-25", "2026-03-18"),                   # Tiphera & Tiana
    ("gacha_pickup_combatant_30097", "gacha_pickup_supporter_1025",
     "2026-03-18", "2026-04-08"),                   # Rita & Ivy
    ("gacha_pickup_combatant_1061", "gacha_pickup_supporter_30053",
     "2026-04-08", "2026-05-05"),                   # Diana & Sophia
    ("gacha_pickup_combatant_30093", "gacha_pickup_supporter_30094",
     "2026-04-29", "2026-05-27"),                   # Heidemarie & Sylvia
    ("gacha_pickup_combatant_1055", "gacha_pickup_supporter_30095",
     "2026-05-27", "2026-06-17"),                   # Adelheid & Clara
    ("gacha_pickup_combatant_1069", "gacha_pickup_supporter_1070",
     "2026-06-17", "2026-07-08"),                   # Tenebria & Aria
    ("gacha_pickup_combatant_30048", "gacha_pickup_supporter_30092",
     "2026-07-08", "2026-07-29"),                   # Fei & Ruixiang
    ("gacha_pickup_combatant_30113", "gacha_pickup_supporter_30114",
     "2026-07-29", "2026-08-19"),                   # Hilde & Eunie
    ("gacha_pickup_combatant_30115", "gacha_pickup_supporter_30116",
     "2026-08-19", "2026-09-09"),                   # Arabella & Licinia
    ("gacha_pickup_combatant_30117", "gacha_pickup_supporter_30118",
     "2026-09-09", "2026-09-30"),                   # Olga & Emilie
    ("gacha_pickup_combatant_30075_1", "gacha_pickup_supporter_30076_1",
     "2026-09-30", "2026-10-21"),                   # Sereniel & Peko, Seasonal
    ("gacha_pickup_combatant_30134", "gacha_pickup_supporter_30135",
     "2026-10-21", "2026-12-02"),                   # Rossweisse & Sig
    ("gacha_pickup_combatant_30136", "gacha_pickup_supporter_30137",
     "2026-11-11", "2026-12-02"),                   # Blazebell & Vivian
    ("gacha_pickup_combatant_30138", "gacha_pickup_supporter_30139",
     "2026-12-02", "2026-12-23"),                   # Dahlia & Edelyn
    ("gacha_pickup_combatant_30142", "gacha_pickup_supporter_30143",
     "2026-12-23", "2027-01-13"),                   # Ethea & Tonya
)

# The reruns, in the same shape. **Their changeover hour varies** -- one
# opened at 02:00 UTC beside a release, the rest at 18:00 -- so a rerun
# is taken as open for the whole of its first and last day: a pull near
# one is left unknown rather than given to the release banner beside it.
RERUN_BANNERS = (
    ("gacha_pickup_combatant_1062_1", "gacha_pickup_supporter_30045_1",
     "2026-06-17", "2026-07-08"),                   # Haru & Asteria
    ("gacha_pickup_combatant_1057_2", "gacha_pickup_supporter_30044_2",
     "2026-07-21", "2026-08-11"),                   # Yuki & Westmacott
    ("gacha_pickup_combatant_1060_1", "gacha_pickup_supporter_30046_1",
     "2026-08-11", "2026-09-01"),                   # Chizuru & Itsuku
    ("gacha_pickup_combatant_1052_1", "gacha_pickup_supporter_20002_1",
     "2026-09-22", "2026-10-13"),                   # Narja & Gaya
    ("gacha_pickup_combatant_30047_1", "gacha_pickup_supporter_30091_1",
     "2026-10-13", "2026-11-03"),                   # Nine & Alcea
    ("gacha_pickup_combatant_30084_1", "gacha_pickup_supporter_30085_1",
     "2026-11-03", "2026-11-24"),                   # Tiphera & Tiana
    ("gacha_pickup_combatant_30097_1", "gacha_pickup_supporter_1025_1",
     "2026-11-24", "2026-12-15"),                   # Rita & Ivy
)

CHANGEOVER_HOUR = 2        # UTC


def _utc(day, hour=0):
    return datetime.strptime(day, "%Y-%m-%d").replace(
        hour=hour, tzinfo=UTC).timestamp()


def _windows(banners, opens_hour, closes_after, suffix):
    """[(pool, gacha id, opens, closes)] in epoch seconds, each in the
    pickup pool of its kind plus `suffix`: which list a banner is in
    says its counter, a Seasonal rerun's included, before any rates are
    read to say it."""
    out = []
    for combatant, supporter, first, last in banners:
        for gacha_id in (combatant, supporter):
            m = PICKUP_ID.match(gacha_id)
            pool = ("pickup_%s%s" % (m.group(1), suffix) if m
                    else pool_of(gacha_id))
            out.append((pool, gacha_id, _utc(first, opens_hour),
                        _utc(last, opens_hour) + closes_after))
    return out


_RELEASE_WINDOWS = _windows(RELEASE_BANNERS, CHANGEOVER_HOUR, 0, "")
_RERUN_WINDOWS = _windows(RERUN_BANNERS, 0, 86400, "_rerun")


def dated_banner(pool, at):
    """The rate-up banner a pull of `pool` at `at` came from, or None.

    Only where exactly one release banner of that kind was open and no
    rerun of it ran alongside: hub-czn filed a rerun's pulls under the
    rate-up's name too, so a pull made while both were open could have
    come from either -- and the two do not share a pity counter.
    """
    if beside_a_rerun(pool, at):
        return None
    open_now = [g for p, g, opens, closes in _RELEASE_WINDOWS
                if p == pool and opens <= at < closes]
    return open_now[0] if len(open_now) == 1 else None


def beside_a_rerun(pool, at):
    """Whether a rerun of `pool`'s kind was open at `at`."""
    rerun_pool = pool + "_rerun"
    return any(p == rerun_pool and opens <= at < closes
               for p, _g, opens, closes in _RERUN_WINDOWS)


# -------------------------------------------------------------- rarity

# **The one statement of a unit's rarity the game makes.** Every
# `gacha/get_rate` reply lists what its banner can pay, grouped by tier:
# `general_ssr_c_1004`, `pickup_c_16_rateup_ssr_c_30117`,
# `general_r_s_20010`. It names a unit released last week, where the
# CHARACTERS and PARTNERS tables name only what someone has typed in --
# and a new 5-star read as a 3-star leaves every pity after it wrong.
#
# The Prism Module lists card items (`card_factor_ssr_5201083`), not
# units, with no kind letter, so its entries never match.
POOL_ENTRY = re.compile(r"_(ssr|sr|r)_[cs]_(?:\d+_)*?(\d+)$")
TIER_STARS = {"ssr": 5, "sr": 4, "r": 3}


def tiers_from_rates(rates):
    """{res_id: stars} out of every captured banner's pool lists."""
    tiers = {}
    for entry in (rates or {}).values():
        pools = entry.get("pools") if isinstance(entry, dict) else None
        if not isinstance(pools, dict):
            continue
        for ids in pools.values():
            for pool_id in ids if isinstance(ids, list) else ():
                m = POOL_ENTRY.search(str(pool_id))
                if m:
                    tiers[int(m.group(2))] = TIER_STARS[m.group(1)]
    return tiers


def _unit_tables():
    from game_data import CHARACTERS, PARTNERS
    return CHARACTERS, PARTNERS


def stars_of(res_id, tiers):
    """A unit's stars: the game's word first, the tables' second, None
    where neither knows -- never a guess, which is what made a new
    5-star count as a 3-star."""
    if res_id in tiers:
        return tiers[res_id]
    characters, partners = _unit_tables()
    unit = characters.get(res_id) or partners.get(res_id)
    grade = unit.get("grade") if isinstance(unit, dict) else None
    return grade if grade in (3, 4, 5) else None


def unit_name(res_id):
    """What the tables call a unit, or its bare id."""
    characters, partners = _unit_tables()
    unit = characters.get(res_id) or partners.get(res_id)
    name = unit.get("name") if isinstance(unit, dict) else None
    return name if name and name != "Unknown" else "#%d" % res_id


# ---------------------------------------------------------------- luck

# **The 5-star schedule every banner shares**, from the Probabilities
# notices: the base rate up to the 57th pull, 4.5 points more on each
# pull from the 58th through the 69th, and a 5-star certain on the 70th.
# Not on the wire -- so `schedule_matches` holds it to what IS: a
# banner's consolidated rate, which the schedule must reproduce before
# any luck figure is drawn from it.
#
# **Every 5-star resets the count.** The rate-up notices describe a lost
# 50/50 as the count running on to a guaranteed rate-up at the 140th,
# which reads like a count that only a rate-up resets. It is not: only a
# count reset by every 5-star reproduces the consolidated rates printed
# beside that text -- 2.14343% at a 1% base, 3.52734% at 3% -- where the
# other reading gives 2.78%. The game's own counters agree wherever the
# two readings differ.
SOFT_PITY_FROM = 58
SOFT_PITY_STEP = 0.045
HARD_PITY = 70

# A banner's rates may differ from the schedule's by rounding, and by
# nothing more.
SCHEDULE_TOLERANCE = 1e-6


def chance_at(pull, base):
    """The 5-star chance on the `pull`th pull since the last 5-star."""
    if pull >= HARD_PITY:
        return 1.0
    if pull >= SOFT_PITY_FROM:
        return min(1.0, base + SOFT_PITY_STEP * (pull - SOFT_PITY_FROM + 1))
    return base


def cycle_odds(base):
    """[P(the 5-star lands on pull n)] for n = 0..HARD_PITY."""
    odds = [0.0] * (HARD_PITY + 1)
    alive = 1.0
    for pull in range(1, HARD_PITY + 1):
        p = chance_at(pull, base)
        odds[pull] = alive * p
        alive *= 1.0 - p
    return odds


def pulls_per_five(base):
    """How many pulls a 5-star takes on average under the schedule."""
    return sum(n * p for n, p in enumerate(cycle_odds(base)))


def base_rate(rates):
    """The 5-star base chance a rates reply states, or None."""
    r = (rates or {}).get("rates") or {}
    total = r.get("total_ratio") or 0
    five = (r.get("ssr_ratio") or 0) + (r.get("ssr_rate_up_success_ratio")
                                        or 0)
    return five / total if total and five else None


def consolidated_five(rates):
    """The 5-star chance including pity, as the game states it."""
    r = (rates or {}).get("rates") or {}
    info = (rates or {}).get("total_rate_info") or {}
    total = r.get("total_ratio") or 0
    five = (info.get("total_ssr_pool_pct") or 0) + (
        info.get("total_ssr_rate_up_pool_pct") or 0)
    return five / total if total and five else None


def consolidated_four(rates):
    """The 4-star chance including pity, as the game states it."""
    r = (rates or {}).get("rates") or {}
    info = (rates or {}).get("total_rate_info") or {}
    total = r.get("total_ratio") or 0
    four = sum(info.get(key) or 0 for key in (
        "total_sr_pool_pct", "total_sr_rate_up_pool_pct",
        "total_sr_combatant_pool_pct", "total_sr_supporter_pool_pct"))
    return four / total if total and four else None


def schedule_matches(rates):
    """True when the schedule reproduces this banner's stated rate."""
    base, stated = base_rate(rates), consolidated_five(rates)
    if base is None or stated is None:
        return False
    return abs(1.0 / pulls_per_five(base) - stated) <= SCHEDULE_TOLERANCE


# The families with a 50/50, for one whose rates have not been read
# yet: the Probabilities notices give one to both Combatant rate-ups
# and to nothing else. An import read before any capture would
# otherwise count no 50/50 at all. Once a banner's rates are read,
# they decide.
FIFTY_FIFTY_POOLS = frozenset({"pickup_combatant",
                               "pickup_combatant_rerun"})


def has_fifty_fifty(rates):
    """Whether a banner splits its 5-star chance with a rate-up.

    A Combatant rate-up does, between `ssr_rate_up_success_ratio` and
    `ssr_ratio`. A Partner rate-up and the Prism Module put all of it on
    the target, and a Normal Rescue has no target to split it with.
    """
    r = (rates or {}).get("rates") or {}
    return bool(r.get("ssr_rate_up_success_ratio")) and bool(
        r.get("ssr_ratio"))


def fifty_chance(rates):
    """The chance a 50/50 is won, from the split `has_fifty_fifty`
    reads. The notices' one half where the rates have not been read."""
    r = (rates or {}).get("rates") or {}
    up = r.get("ssr_rate_up_success_ratio") or 0
    other = r.get("ssr_ratio") or 0
    return up / (up + other) if up and other else 0.5


def won_fewer(trials, won):
    """The share of players who won fewer 50/50s than `won`, out of
    `trials` -- each trial its chance of a win -- with half of a tie,
    as `luckier_than` counts one."""
    odds = [1.0]
    for p in trials:
        odds = [(odds[k] if k < len(odds) else 0.0) * (1 - p)
                + (odds[k - 1] * p if k else 0.0)
                for k in range(len(odds) + 1)]
    if not trials:
        return None
    return sum(odds[:won]) + odds[won] / 2


# (base rate) -> [odds of the total pulls k 5-stars took], k = 0, 1, ...
# Built one 5-star at a time and kept for the session, so a new 5-star
# costs one step rather than the whole table.
_SUM_ODDS = {}


def _sum_odds(base, count):
    table = _SUM_ODDS.setdefault(base, [[1.0]])
    step = guarded_odds(*base[1:]) if isinstance(base, tuple) \
        else cycle_odds(base)
    while len(table) <= count:
        table.append(_one_more_cycle(table[-1], step))
    return table[count]


def guarded_odds(chance, guarantee):
    """[P(the hit lands on pull n)] for n = 0..`guarantee`, at a flat
    `chance` a pull and a hit certain on the last."""
    return [0.0] + [chance * (1 - chance) ** (n - 1)
                    for n in range(1, guarantee)] \
        + [(1 - chance) ** (guarantee - 1)]


def _one_more_cycle(prev, step):
    """`prev` convolved with one cycle: out[j] = the sum over n of
    prev[j - n] * step[n], n = 1..the cycle's last pull.

    Each output is one `_sumprod` over a slice, which runs the
    multiply-adds in C: the tables are built on the UI thread when the
    Stats & Gacha History tab first opens, and are most of what that
    open costs.

    Odds under 1e-18 at either end of `prev` are left out -- nothing
    they add survives into a figure the tab shows.
    """
    lo, hi = 0, len(prev)
    while lo < hi and prev[lo] < 1e-18:
        lo += 1
    while hi > lo and prev[hi - 1] < 1e-18:
        hi -= 1
    longest = len(step) - 1
    out = [0.0] * (len(prev) + longest)
    core = prev[lo:hi]
    back = step[longest:0:-1]           # step[longest], ..., step[1]
    m = len(core)
    for j in range(1, m + longest):
        # core[i] meets step[j - i], for i in [first, last).
        first = j - longest if j > longest else 0
        last = min(m, j)
        if last - first == longest:
            out[lo + j] = _sumprod(core[first:last], back)
        else:
            out[lo + j] = _sumprod(
                core[first:last],
                back[longest - j + first:longest - j + last])
    return out


# `math.sumprod` arrived in Python 3.12. The same sum without it, for an
# older interpreter running from source.
_sumprod = getattr(math, "sumprod", None) or (
    lambda a, b: sum(map(operator.mul, a, b)))  # noqa: B912 -- map's strict= is 3.14's


def luckier_than(pities, base):
    """The share of players who needed MORE pulls for as many 5-stars.

    Exact under the schedule: the pulls behind `len(pities)` 5-stars are
    a sum of that many independent cycles, and this is the chance that
    sum comes out above this history's -- half of any tie counting as
    luckier, so a history that took exactly the typical number of pulls
    sits in the middle rather than at one end.
    """
    if not pities or not base:
        return None
    odds = _sum_odds(base, len(pities))
    took = sum(pities)
    above = sum(odds[took + 1:])
    same = odds[took] if took < len(odds) else 0.0
    return above + same / 2


# (chance, hits) -> [odds of the total pulls they took], for `_flat_odds`.
_FLAT_ODDS = {}
# Where a flat table stops: the odds left past it are under this.
FLAT_TAIL = 1e-15


def _flat_odds(chance, count):
    """[P(`count` hits took exactly t pulls)], t = 0, 1, ..., at a flat
    `chance` every pull and no pity: the negative binomial, cut where
    what is left is under `FLAT_TAIL`. Built in logs, so a long history's
    first odds are tiny rather than nothing; kept for the session."""
    key = (chance, count)
    if key not in _FLAT_ODDS:
        if count <= 0 or not 0 < chance < 1:
            return [1.0]
        out = [0.0] * count
        log_p, log_miss = count * math.log(chance), math.log1p(-chance)
        t, held = count, 0.0
        mean = count / chance
        while held < 1 - FLAT_TAIL or t < mean:
            p = math.exp(log_p)
            out.append(p)
            held += p
            if t > 50 * mean + 1000:
                break
            log_p += math.log(t / (t + 1 - count)) + log_miss
            t += 1
        _FLAT_ODDS[key] = out
    return _FLAT_ODDS[key]


def _odds_table(base, count):
    """The odds of the pulls `count` hits took: a sum of cycles, or the
    negative binomial of a flat chance with no guarantee
    (`FLAT`, chance)."""
    if isinstance(base, tuple) and len(base) == 2:
        return _flat_odds(base[1], count)
    return _sum_odds(base, count)


def luckier_than_across(groups):
    """`luckier_than` over several pools at once.

    `groups` is `(base, pities)` per pool, `base` a scheduled pool's rate
    or a flat chance's key (`FLAT`). The share of players who needed more
    pulls IN TOTAL for as many 5-stars on each pool as this history got.
    **Not an average of the pools' own figures**: being a little unlucky
    on each adds up, so the whole can sit further out than any one of
    them.

    Pools on one base rate are one sum of cycles. Different base rates
    are convolved, all but the last in full -- the last is read off its
    tail, which is what keeps two long histories from costing a full
    product of their tables. The flat chance with no guarantee goes
    last: its table is the longest.
    """
    by_base = {}
    for base, pities in groups:
        if base and pities:
            by_base.setdefault(base, []).extend(pities)
    if not by_base:
        return None
    took = sum(sum(pities) for pities in by_base.values())
    tables = [_odds_table(base, len(pities)) for base, pities in sorted(
        by_base.items(), key=lambda item: (isinstance(item[0], tuple)
                                           and 4 - len(item[0]),
                                           item[0]))]
    odds = [1.0]
    for table in tables[:-1]:
        odds = _convolve(odds, table)
    last = tables[-1]
    tail = [0.0] * (len(last) + 1)          # tail[i] = P(last >= i)
    for i in range(len(last) - 1, -1, -1):
        tail[i] = tail[i + 1] + last[i]
    luckier = 0.0
    for before, p in enumerate(odds):
        if p < 1e-18:
            continue
        need = took - before
        above = tail[max(0, need + 1)] if need + 1 < len(tail) else 0.0
        same = last[need] if 0 <= need < len(last) else 0.0
        luckier += p * (above + same / 2)
    return luckier


def _convolve(a, b):
    """The odds of two totals' sum, each output one `_sumprod`, as in
    `_one_more_cycle`."""
    if len(a) < len(b):
        a, b = b, a
    back, m, n = b[::-1], len(a), len(b)
    out = []
    for j in range(m + n - 1):
        # a[i] meets b[j - i], which is back[n - 1 - j + i].
        first, last = max(0, j - n + 1), min(m, j + 1)
        out.append(_sumprod(a[first:last],
                            back[n - 1 - j + first:n - 1 - j + last]))
    return out


def luck_rank(luckier):
    """`Top 12%` or `Bottom 27%`, from `luckier_than`'s share.

    **Named from whichever end the history sits nearer**, so the number
    is always the small one and the word says which way is good: a bare
    `Top 93%` would read as praise and mean the opposite. The middle
    itself is `Top 50%`. Under 1% it takes a decimal, `Top 0.4%`, and
    under a tenth reads `<0.1%` rather than rounding to a `0%` nobody
    can be in.
    """
    if luckier is None:
        return None
    word, share = ("Top", 1 - luckier) if luckier >= 0.5 else (
        "Bottom", luckier)
    # Decided on the tenths: rounding to whole percents first would put
    # 0.8% at `1%` before the decimal was ever reached.
    tenths = int(1000 * share + 0.5)
    if tenths >= 10:
        return "%s %d%%" % (word, int(100 * share + 0.5))
    return "%s %s" % (word, "<0.1%" if tenths < 1
                      else "%.1f%%" % (tenths / 10))


# ------------------------------------------------------------- the pulls

WON = "Won"
LOST = "Lost"
GUARANTEED = "Guaranteed"
# The rate-up unit, after a stretch where nobody can say whether the
# last 50/50 was lost -- a win or a guarantee, and no telling which.
RATE_UP = "Rate-up"
UNKNOWN = "?"


class Pull:
    """One pull, with everything the tab shows about it."""

    __slots__ = ("pool", "number", "at", "res_id", "stars", "pity",
                 "gacha_id", "featured", "outcome", "source")

    def __init__(self, **fields):
        for name in self.__slots__:
            setattr(self, name, fields.get(name))


class PoolStats:
    """What one pool's history adds up to."""

    def __init__(self):
        self.pulls = 0
        self.fives = 0
        self.fours = 0
        self.unknown = 0
        # Every 5-star's pity, oldest first, and whether the first of
        # them is only a floor -- a history that starts mid-cycle cannot
        # say how many pulls came before its first line.
        self.five_pities = []
        self.first_partial = True
        self.four_pities = []
        self.pity_now = 0
        self.avg_pity = None
        self.expected_pity = None
        self.luckier_than = None
        self.four_avg = None
        self.four_expected = None
        # None where the pool has no 50/50 to count.
        self.won = self.lost = self.guaranteed = None
        self.game_pity = None
        # Pulls since the last 4-star, the history's and the game's. A
        # 5-star does not reset it -- the game's counter says so.
        self.four_now = 0
        self.game_four = None
        self.game_updated = None
        self.behind = False
        # Behind, and last read more than `URGENT_AFTER_DAYS` ago.
        self.urgent = False
        # (newest pull kept before, oldest read after) where a Rescue
        # records read stopped short of what was already kept, so the
        # pulls between may be missing. See `reach_gaps`.
        self.gap = None
        self.read_at = None
        self.first_at = None
        self.last_at = None
        # What `luckier_than_across` takes for the Card Skin Packs, their
        # cycles with the guarantee and those before it apart; None for
        # a scheduled pool, whose rates give it (`_luck_groups`).
        self.luck_groups = None


class Pool:
    def __init__(self, pool):
        self.pool = pool
        self.label = pool_label(pool)
        self.pulls = []                  # oldest first
        self.stats = PoolStats()


class History:
    """Every pool's pulls and stats, plus what went wrong reading them."""

    def __init__(self):
        self.pools = {}
        self.notes = []
        self.rates = {}
        self.pity = {}
        self.batches = []
        self.overall = Overall()
        # The Card Skin Packs' records, and each skin's and pack's name
        # as the capture kept it -- what an export carries.
        self.skin_records = []
        self.skin_names = {}
        self.skin_pack_names = {}

    def ordered(self):
        """The Rescue families in the tab's order, then the Card Skin
        Packs."""
        known = [self.pools[p] for p in POOL_ORDER if p in self.pools]
        rest = sorted(p for p in self.pools
                       if p not in POOL_ORDER and p != SKIN_POOL)
        skins = [self.pools[SKIN_POOL]] if SKIN_POOL in self.pools else []
        return known + [self.pools[p] for p in rest] + skins

    @property
    def total(self):
        return sum(len(p.pulls) for p in self.pools.values())


class Standout:
    """One record: how many pulls it took, or how many 5-stars a streak
    held, and the 5-star pulls behind it, oldest first."""

    def __init__(self, count, pulls):
        self.count = count
        self.pulls = pulls


class Overall:
    """What the pools add up to together -- `across_pools`.

    **The Prism Module Observation is kept apart**, because it spends its
    own currency and pays a 5-star three times as often: where it would
    dominate a figure, the figure is given without it, and the Module's
    records are its own. **So are the Card Skin Packs** (`SKIN_POOL`),
    whose pulls buy no unit: one luck figure holds them beside every
    Rescue, and their records are their own.
    """

    def __init__(self):
        # `luckier_than` shares: the Combatant and Partner Rescues, then
        # those and the Prism Module, then those and the Card Skin Packs.
        self.luck_without_prism = None
        self.luck_with_prism = None
        self.luck_with_skins = None
        self.pulls_without_prism = 0
        # Every Combatant rate-up's 50/50s, reruns included.
        self.fifty_won = self.fifty_lost = 0
        self.fifty_luck = None
        # Pulls per rate-up Combatant, and what the schedule and the
        # 50/50 make that on average.
        self.rate_up_avg = None
        self.rate_up_expected = None
        # The records, each every `Standout` tied for it, oldest first.
        self.fastest, self.slowest = [], []
        self.fastest_rate_up, self.slowest_rate_up = [], []
        self.streak = []
        self.prism_fastest, self.prism_slowest = [], []
        self.prism_streak = []
        self.skin_fastest, self.skin_slowest = [], []
        self.skin_streak = []


# ------------------------------------------------------------ batches

def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _int_list(value):
    """A list of ints out of a list, or out of the JSON text the wire
    sends in its place -- `"[1009,30117]"`, not a list."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        n = _int(item)
        if isinstance(item, bool) or (not n and item not in (0, "0")):
            return []
        out.append(n)
    return out


def batch_from_record(record, source=None):
    """A wire record, or a batch already in this module's shape, as a
    batch: one `gacha/run`'s pulls, in the order they came out."""
    if not isinstance(record, dict):
        return None
    gacha_id = str(record.get("gacha_id") or "") or None
    reward = _int_list(record.get("reward"))
    at = _int(record.get("createAt"))
    pool = record.get("pool") or (pool_of(gacha_id) if gacha_id else None)
    if not reward or at <= 0 or not pool:
        return None
    prism = _int_list(record.get("prism"))
    rid = record.get("id")
    return {
        "id": str(rid) if rid not in (None, "") else None,
        "gacha_id": gacha_id,
        "pool": str(pool),
        "createAt": at,
        "reward": reward,
        "prism": prism if len(prism) == len(reward) else None,
        "from": source or record.get("from"),
    }


# hub-czn named its banners from the id, lossily: every Combatant
# rate-up, reruns included, became one name, and so did anything with
# `supporter` in it. The rest it title-cased, which reverses exactly.
HUB_CZN_POOLS = {
    "Seasonal Combatant Rescue Rate-Up": "pickup_combatant",
    "Seasonal Partner Rescue Rate-Up": "pickup_supporter",
    "Gacha Pickup Supporter": "pickup_supporter",
}


def _hub_czn_banner(name):
    """(pool, gacha_id) for one of hub-czn's banner names. The id is
    None where the name no longer carries it."""
    name = str(name or "").strip()
    if name in HUB_CZN_POOLS:
        return HUB_CZN_POOLS[name], None
    gacha_id = "_".join(name.lower().split())
    if not gacha_id:
        return None, None
    return pool_of(gacha_id), (gacha_id if gacha_id.startswith("gacha_")
                               else None)


class ImportRejected(ValueError):
    """A file this program cannot read a history out of."""


def parse_import(data, source):
    """(batches, skipped) out of any history file this program reads.

    * hub-czn's `Export JSON`: a list of banners, each with its pulls.
      Its rarities, pities and 50/50 flags are its own conclusions and
      are ignored -- every one is worked out again here.
    * A file of the game's own records: hub-czn's and its Tkinter
      predecessor's `rescue_records_*.json`, or this program's
      `captured.json` from another install.
    * This program's own export, and its `imported.json`.

    `skipped` counts pulls that could not be placed in time.
    """
    if isinstance(data, list) and data and all(
            isinstance(b, dict) and "banner_name" in b and "pulls" in b
            for b in data):
        return _parse_hub_czn(data, source)
    if isinstance(data, dict) and isinstance(data.get("batches"), list):
        rows = data["batches"]
    elif isinstance(data, dict) and isinstance(data.get("records"), list):
        rows = data["records"]
    elif isinstance(data, list) and data and all(
            isinstance(r, dict) and "gacha_id" in r for r in data):
        rows = data
    elif isinstance(data, dict) and "characters" in data and "summary" in data:
        raise ImportRejected(
            "This is hub-czn's older summary export. It lists only the "
            "4-star and 5-star pulls, so the history cannot be rebuilt "
            "from it.")
    else:
        raise ImportRejected(
            "No pull history found. Gacha History reads hub-czn's Export "
            "JSON, a file of the game's own records, or its own export.")
    batches, skipped = [], 0
    for row in rows:
        batch = batch_from_record(row, source)
        if batch is None:
            skipped += 1
        else:
            batches.append(batch)
    return batches, skipped


def _parse_hub_czn(banners, source):
    batches, skipped = [], 0
    for banner in banners:
        pool, gacha_id = _hub_czn_banner(banner.get("banner_name"))
        pulls = banner.get("pulls") if isinstance(banner.get("pulls"),
                                                  list) else []
        if pool is None:
            skipped += len(pulls)
            continue
        # A batch is every pull one banner stamped with one second, in
        # the order hub-czn numbered them -- which is the order they
        # came out of the game.
        by_second = {}
        for pull in sorted((p for p in pulls if isinstance(p, dict)),
                           key=lambda p: _int(p.get("pull_number"))):
            at, res_id = _int(pull.get("timestamp")), _int(pull.get("res_id"))
            if at <= 0 or res_id <= 0:
                skipped += 1
                continue
            by_second.setdefault(at, []).append(res_id)
        for at, reward in by_second.items():
            batches.append({"id": None, "gacha_id": gacha_id, "pool": pool,
                            "createAt": at, "reward": reward, "prism": None,
                            "from": source})
    return batches, skipped


def _batch_key(batch):
    return (batch["pool"], batch["createAt"])


def _same_content(batch):
    return (batch["createAt"], tuple(batch["reward"]))


# ----------------------------------------------------------- the files

class StoreError(Exception):
    """A history file that could not be written safely. The file on
    disk is unchanged."""


def folder_in(snapshots):
    return Path(snapshots) / FOLDER


def backup_of(path):
    return path.with_name(path.name + BACKUP)


def temp_of(path):
    return path.with_name(path.name + TEMP)


def read_store(path):
    """(data, note) for one history file.

    **Falls back to the backup** where the file is missing or will not
    parse. The write renames the file to its backup BEFORE putting the
    new copy in its place, so a crash between the two leaves only the
    backup -- and reading nothing there would show an empty history and
    let the next write start one.
    """
    path = Path(path)
    tried = []
    for candidate in (path, backup_of(path)):
        if not candidate.exists():
            continue
        try:
            with open(candidate, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            tried.append("%s: %s" % (candidate.name, e))
            continue
        if not isinstance(data, dict):
            tried.append("%s: not a history file" % candidate.name)
            continue
        note = None
        if candidate != path:
            note = ("%s is missing or unreadable; showing its backup"
                    % path.name)
        return data, note
    return {}, ("; ".join(tried) if tried else None)


def _replace(src, dst):
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == REPLACE_TRIES - 1:
                raise
            time.sleep(REPLACE_WAIT)


def _rows_kept(before, after, key):
    """Problems, where a row held before is missing or changed after."""
    held = {key(row): row for row in after}
    problems = []
    for row in before:
        k = key(row)
        if k not in held:
            problems.append("%r went missing" % (k,))
        elif held[k] != row:
            problems.append("%r changed" % (k,))
    return problems


def write_verified(path, data, rows_field, must_hold, key):
    """Write `data` over `path` by way of a checked copy.

    1. The merged data goes to `<name>.tmp`, flushed to disk.
    2. It is read back. It must equal what was meant to be written, and
       every row of `must_hold` -- what the file held before, and what
       was added -- must be in its `rows_field` unchanged, matched by
       `key`.
    3. `<name>` becomes `<name>.bak`. **The rename replaces the older
       backup**, which is how the older one goes: there is only ever the
       one, and it is the file as it stood before this write.
    4. The copy becomes `<name>`.

    Anything failing before step 3 leaves `<name>` exactly as it was, and
    raises StoreError saying what.
    """
    path = Path(path)
    tmp, bak = temp_of(path), backup_of(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        with open(tmp, encoding="utf-8") as f:
            back = json.load(f)
    except (OSError, ValueError) as e:
        _discard(tmp)
        raise StoreError("the copy of %s could not be written: %s"
                         % (path.name, e)) from e
    rows = back.get(rows_field) if isinstance(back, dict) else None
    problems = [] if back == data else ["the copy does not read back as "
                                        "what was written"]
    if not isinstance(rows, list):
        problems.append("the copy holds no %s" % rows_field)
    else:
        problems += _rows_kept(must_hold, rows, key)
    if problems:
        _discard(tmp)
        raise StoreError("the copy of %s failed its check (%s), so %s is "
                         "unchanged" % (path.name, "; ".join(problems[:3]),
                                        path.name))
    try:
        if path.exists():
            _replace(path, bak)
        _replace(tmp, path)
    except OSError as e:
        # The file went to its backup and the copy could not follow:
        # put it back rather than leave the history on the backup alone.
        if not path.exists() and bak.exists():
            try:
                _replace(bak, path)
            except OSError:
                pass
        _discard(tmp)
        raise StoreError("%s could not be replaced: %s" % (path.name, e)) from e


def _discard(path):
    try:
        Path(path).unlink()
    except OSError:
        pass


def skin_pull_count(records):
    """How many pulls Card Skin Pack records hold."""
    return sum(len(_int_list(r.get("reward"))) for r in records
               if isinstance(r, dict))


def parse_skin_import(data):
    """(records, {"skin_names": ..., "skin_pack_names": ...}): the Card
    Skin Pack records a file holds -- this program's export, its
    `imported.json`, or a `captured.json` from another install, its
    pulls kept off their replies among them -- and the names kept for
    them. Nothing where the file has none."""
    if not isinstance(data, dict):
        return [], {}
    held = data.get("card_skins") if isinstance(data.get("card_skins"),
                                                dict) else data
    rows = [r for key in ("records", "skin_records", "skin_pulls")
            for r in (held.get(key) or []) if isinstance(r, dict)
            and r.get("card_skin_package_id") and _int_list(r.get("reward"))]
    names = {field: dict(held.get(field) or {})
             for field in ("skin_names", "skin_pack_names")}
    return rows, names


def merge_import(folder, batches, skins=(), skin_names=None):
    """Add imported batches, and Card Skin Pack records with their kept
    names, to `imported.json`. Returns (added, known) counted in PULLS,
    the packs' among them: `known` were already imported."""
    path = folder_in(folder) if Path(folder).name != FOLDER else Path(folder)
    target = path / IMPORTED
    held, note = read_store(target)
    if note and not held:
        raise StoreError("%s could not be read (%s), so nothing was added "
                         "to it" % (IMPORTED, note))
    before = [b for b in (batch_from_record(r) for r in
                          held.get("batches") or []) if b is not None]
    have = {_batch_key(b) for b in before} | {
        _same_content(b) for b in before}
    fresh, known = [], 0
    for batch in batches:
        if _batch_key(batch) in have or _same_content(batch) in have:
            known += len(batch["reward"])
            continue
        have.add(_batch_key(batch))
        have.add(_same_content(batch))
        fresh.append(batch)
    skins_before = [r for r in held.get("skin_records") or []
                    if isinstance(r, dict)]
    keys = {_skin_key(r) for r in skins_before}
    new_skins = []
    for row in skins:
        if _skin_key(row) in keys:
            known += len(_int_list(row.get("reward")))
            continue
        keys.add(_skin_key(row))
        new_skins.append(row)
    names = {field: dict(held.get(field) or {})
             for field in ("skin_names", "skin_pack_names")}
    for field, more in (skin_names or {}).items():
        if field in names:
            names[field].update({k: v for k, v in more.items()
                                 if k not in names[field]})
    if fresh or new_skins or any(
            names[f] != (held.get(f) or {}) for f in names):
        merged = sorted(before + fresh,
                        key=lambda b: (b["createAt"], b["pool"]))
        write_verified(target, dict(
            {"kind": IMPORT_KIND, "version": VERSION, "batches": merged,
             "skin_records": sorted(skins_before + new_skins,
                                    key=_skin_key)}, **names),
            "batches", before + fresh, _batch_key)
    return (sum(len(b["reward"]) for b in fresh)
            + sum(len(_int_list(r.get("reward"))) for r in new_skins), known)


def export(history, path):
    """Write every batch the history holds, the rates it knows, and the
    Card Skin Packs' records with the names kept for them, to a file
    this program can import again."""
    data = {
        "kind": EXPORT_KIND,
        "version": VERSION,
        "exported": datetime.now().isoformat(timespec="seconds"),
        "batches": history.batches,
        "rates": history.rates,
        "card_skins": {"records": history.skin_records,
                       "skin_names": history.skin_names,
                       "skin_pack_names": history.skin_pack_names},
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    return sum(len(b["reward"]) for b in history.batches) + sum(
        len(_int_list(r.get("reward"))) for r in history.skin_records)


# ------------------------------------------------------------- reading

def load(folder, now=None):
    """Everything in the history folder, merged and worked out.

    `folder` is the snapshots folder or the history folder itself. A
    banner whose rates were never read here takes the game client's
    (`game_client.known_banner_rates`), which is what gives an imported
    banner its 50/50s.
    """
    folder = Path(folder)
    if folder.name != FOLDER:
        folder = folder_in(folder)
    history = History()
    captured, note = read_store(folder / CAPTURED)
    if note:
        history.notes.append(note)
    imported, note = read_store(folder / IMPORTED)
    if note:
        history.notes.append(note)

    import game_client
    history.rates = dict(game_client.known_banner_rates())
    own = captured.get("rates")
    history.rates.update(own if isinstance(own, dict) else {})
    # Before any record is given its pool: the rates say which reruns
    # count with the releases. See `GENERAL_POOL_ID`.
    note_general_pool(history.rates)
    history.pity = captured.get("pity") if isinstance(
        captured.get("pity"), dict) else {}
    read = captured.get("read") if isinstance(captured.get("read"),
                                              dict) else {}

    game = [b for b in (batch_from_record(r, "game") for r in
                        captured.get("records") or []) if b is not None]
    # Pulls the capture kept off their own replies, until the game's
    # record of each comes in. They count as the game's against an
    # import: they name their banner and their Prism units.
    game_slots = {_batch_key(b) for b in game}
    game_contents = {_same_content(b) for b in game}
    game += [b for b in (batch_from_record(r, "pull") for r in
                         captured.get("pulls") or [])
             if b is not None and _batch_key(b) not in game_slots
             and _same_content(b) not in game_contents]
    # **The game's own record wins wherever it covers the same pulls.**
    # An import is matched to a captured record by the record's id, by
    # its pool and second, or by its second and every unit in it -- the
    # last because hub-czn filed the Normal Partner Rescue under the
    # same name as the Partner rate-up, and only the units can say two
    # batches in different pools are one.
    ids = {b["id"] for b in game if b["id"]}
    slots = {_batch_key(b) for b in game}
    contents = {_same_content(b) for b in game}
    kept = []
    for raw in imported.get("batches") or []:
        batch = batch_from_record(raw)
        if batch is None:
            continue
        if (batch["id"] and batch["id"] in ids) or _batch_key(batch) in \
                slots or _same_content(batch) in contents:
            continue
        kept.append(batch)
    history.batches = sorted(game + kept, key=_order)
    # Pulls a file filed under the rate-up while a rerun ran beside it
    # may be the rerun's, whose pity is counted apart. Said, because
    # nothing in the file can settle it.
    doubtful = sum(len(b["reward"]) for b in kept
                   if not b["gacha_id"]
                   and beside_a_rerun(b["pool"], b["createAt"]))
    if doubtful:
        history.notes.append(
            "%d imported pull%s made while a rerun ran beside the "
            "rate-up, and may be the rerun's"
            % (doubtful, " was" if doubtful == 1 else "s were"))

    tiers = tiers_from_rates(history.rates)
    by_pool = {}
    for batch in history.batches:
        by_pool.setdefault(batch["pool"], []).append(batch)
    for pool, batches in by_pool.items():
        history.pools[pool] = _work_out(pool, batches, tiers, history)
    # Pools the game counts pulls for and no history has reached yet --
    # read-only knowledge of the pity, and a note that the list is
    # there to be read.
    named = {name: pool for pool, name in PITY_NAMES.items()}
    for name in history.pity:
        pool = name[len("gacha_pity_"):] if name.startswith(
            "gacha_pity_") else None
        pool = named.get(pool, pool)
        if pool and pool not in history.pools:
            history.pools[pool] = _work_out(pool, [], tiers, history)
    history.skin_records = _skin_records(captured, imported)
    for field in ("skin_names", "skin_pack_names"):
        names = {}
        for source in (imported, captured):
            if isinstance(source.get(field), dict):
                names.update(source[field])
        setattr(history, field, names)
    skins = _skin_pool(history.skin_records, captured.get("skin_read"),
                       captured.get("skin_pity"))
    if skins.pulls or skins.stats.read_at:
        history.pools[SKIN_POOL] = skins
    for gacha_id, when in read.items():
        entry = history.pools.get(pool_of(gacha_id))
        if entry and (entry.stats.read_at is None
                      or str(when) > entry.stats.read_at):
            entry.stats.read_at = str(when)
    now = time.time() if now is None else now
    for pool, gap in reach_gaps(history.batches, captured.get("reach"),
                                now).items():
        if pool in history.pools:
            history.pools[pool].stats.gap = gap
    for entry in history.pools.values():
        _judge_freshness(entry, now)
    history.overall = across_pools(history)
    return history


def reach_gaps(batches, reach, now):
    """{pool: (newest pull kept before, oldest read after)} for each
    pool whose Rescue records were read without reaching the pulls
    already kept.

    `reach` is the capture's record of each read (`_note_reach` in the
    addon): one unbroken run of pages from the newest, how far back it
    got, and whether it met anything kept before it began. **A read
    that met nothing kept, with kept pulls older than it reached,
    leaves the pulls between unread** -- the game listed them, but
    nobody turned the page to them.

    A later read of the same pool closes the gap once it reaches back
    past where the gap opens, or to the end of what the game lists; a
    read that reached the end itself leaves nothing more to read. Of
    several gaps open in a pool, the newest is the one reported.

    **A gap older than `GAME_KEEPS_DAYS` is no gap**: every pull it
    could hold has left the game's list, so no read can fill it and a
    warning would stand for good.
    """
    reads = {}
    for row in reach if isinstance(reach, list) else ():
        if (isinstance(row, dict) and row.get("banner")
                and _int(row.get("oldest")) > 0):
            reads.setdefault(pool_of(str(row["banner"])), []).append(row)
    kept = {}
    for batch in batches:
        kept.setdefault(batch["pool"], []).append(batch["createAt"])
    gaps = {}
    for pool, rows in reads.items():
        # In the order they were read: the file appends each one.
        held = sorted(kept.get(pool, ()))
        for index, row in enumerate(rows):
            if row.get("bridged") or row.get("end"):
                continue
            oldest = _int(row["oldest"])
            older = [at for at in held if at < oldest]
            if not older or oldest < now - GAME_KEEPS_DAYS * 86400:
                continue
            opens = older[-1]
            if any(later.get("end") or _int(later.get("oldest")) <= opens
                   for later in rows[index + 1:]):
                continue
            gaps[pool] = (opens, oldest)
    return gaps


def _order(batch):
    rid = batch.get("id")
    return (batch["createAt"], _int(rid) if rid else 0)


def _pool_rates(pool, rates):
    """The newest rates any banner of this pool was read with."""
    best = None
    for gacha_id, entry in rates.items():
        if pool_of(gacha_id) != pool or not isinstance(entry, dict):
            continue
        if best is None or str(entry.get("seen") or "") > str(
                best.get("seen") or ""):
            best = entry
    return best


def _work_out(pool, batches, tiers, history):
    entry = Pool(pool)
    stats = entry.stats
    rates = _pool_rates(pool, history.rates)
    fifty = (has_fifty_fifty(rates) if rates
             else pool in FIFTY_FIFTY_POOLS)
    record = history.pity.get(pity_record_name(pool))
    if isinstance(record, dict):
        # None where a counter is absent: read as 0, a missing count
        # would disagree with the history and call the pool behind.
        for field, name in (("game_pity", "pity_ssr_count"),
                            ("game_four", "pity_sr_count")):
            if record.get(name) is not None:
                setattr(stats, field, _int(record.get(name)))
        stats.game_updated = _int(record.get("updateAt")) or None
        # The record is created by the pool's first pull ever, so a
        # history reaching back that far has no cycle cut short.
        created = _int(record.get("createAt"))
        if batches and created and batches[0]["createAt"] <= created + \
                BEHIND_SLACK:
            stats.first_partial = False

    pity = four = 0
    # None: nobody can say whether the last 50/50 was lost.
    guaranteed = None
    number = 0
    for batch in batches:
        # An imported batch that lost its banner is dated back to one
        # -- see `dated_banner`. The game's own records never need it.
        featured = featured_of(batch["gacha_id"] or dated_banner(
            pool, batch["createAt"]))
        for res_id in batch["reward"]:
            number += 1
            pity += 1
            four += 1
            stars = stars_of(res_id, tiers)
            outcome = None
            if stars is None:
                stats.unknown += 1
            elif stars == 5:
                stats.fives += 1
                stats.five_pities.append(pity)
                pity = 0
                if fifty:
                    outcome, guaranteed = _fifty_fifty(res_id, featured,
                                                       guaranteed)
            elif stars == 4:
                stats.fours += 1
                stats.four_pities.append(four)
                four = 0
            entry.pulls.append(Pull(
                pool=pool, number=number, at=batch["createAt"],
                res_id=res_id, stars=stars,
                pity=stats.five_pities[-1] if stars == 5 else pity,
                gacha_id=batch["gacha_id"], featured=featured,
                outcome=outcome, source=batch.get("from")))
    stats.pulls = number
    stats.pity_now = pity
    stats.four_now = four
    if batches:
        stats.first_at = batches[0]["createAt"]
        stats.last_at = batches[-1]["createAt"]

    complete = stats.five_pities[1:] if stats.first_partial else \
        stats.five_pities
    if complete:
        stats.avg_pity = sum(complete) / len(complete)
    fours = stats.four_pities[1:] if stats.first_partial else \
        stats.four_pities
    if fours:
        stats.four_avg = sum(fours) / len(fours)
    if schedule_matches(rates):
        base = base_rate(rates)
        stats.expected_pity = pulls_per_five(base)
        stats.luckier_than = luckier_than(complete, base)
    four_rate = consolidated_four(rates)
    if four_rate:
        stats.four_expected = 1.0 / four_rate
    if fifty:
        outcomes = [p.outcome for p in entry.pulls if p.outcome]
        stats.won = outcomes.count(WON)
        stats.lost = outcomes.count(LOST)
        stats.guaranteed = outcomes.count(GUARANTEED)
    return entry


def _skin_key(record):
    """(second, skins): what a Card Skin Pack record and a pull kept off
    its reply agree on, as the capture matches them."""
    return _int(record.get("createAt")), tuple(_int_list(record.get("reward")))


def _skin_records(captured, imported):
    """Every Card Skin Pack record the history holds, oldest first: the
    capture's records, its pulls no record covers yet, and the imported
    ones neither covers -- matched by `id`, else by second and skins."""
    records = [r for r in captured.get("skin_records") or []
               if isinstance(r, dict)]
    ids = {str(r.get("id")) for r in records if r.get("id")}
    keys = {_skin_key(r) for r in records}
    for row in (captured.get("skin_pulls") or []) + (
            imported.get("skin_records") or []):
        if isinstance(row, dict) and _skin_key(row) not in keys \
                and not (row.get("id") and str(row["id"]) in ids):
            records.append(row)
            keys.add(_skin_key(row))
    return sorted(records, key=lambda r: (_int(r.get("createAt")),
                                          _int(r.get("id"))))


def _skin_pool(records, read, counted=None):
    """The Card Skin Packs' pool (`SKIN_POOL`) off `records`, oldest
    first (`_skin_records`), last read at `read`: worked out as
    `_work_out` works out a Rescue family, with a Super Rare's pulls in
    place of a 5-star's pity. `counted` is the game's own count of them,
    {"count", "at"}, as the capture kept it.

    **No cycle is cut short.** Each pull has the same chance whatever
    came before it, so the pulls from the first record to the first
    Super Rare count like any after. Luck and the expected averages need
    one chance for every pack pulled on; packs that disagree leave them
    unsaid.

    **Each cycle is judged on the rules it ended under**
    (`GUARANTEE_FROM`): with the guarantee, or with a flat chance
    alone."""
    import game_client
    skins, packs = game_client.known_card_skins()
    entry = Pool(SKIN_POOL)
    stats = entry.stats
    stats.first_partial = False
    stats.read_at = read if isinstance(read, str) else None
    pity = four = number = 0
    # The game's own count: as `pity`, but **the packs bought before the
    # guarantee began were gone over by its rule afterwards**, so a
    # Super Rare's worth of them left the count, paid for in currency.
    toward = 0
    sure = next((held[3] for _pack, held in sorted(packs.items())
                 if len(held) > 3 and held[3]), None)
    chances = set()
    ended = []                      # the guarantee each Super Rare had
    for record in records:
        pack = record.get("card_skin_package_id")
        held = packs.get(pack) or (None, {})
        rates = held[1]
        chances.add((rates.get("SUPER_RARE"), rates.get("RARE")))
        at = _int(record.get("createAt"))
        guarantee = held[3] if len(held) > 3 and at >= GUARANTEE_FROM \
            else None
        dup = _int_list(record.get("dup"))
        for i, res_id in enumerate(_int_list(record.get("reward"))):
            number += 1
            pity += 1
            four += 1
            stars = SKIN_STARS.get((skins.get(res_id) or (None, None))[1])
            toward = 0 if stars == 5 or (
                at < GUARANTEE_FROM and toward + 1 == sure) else toward + 1
            if stars is None:
                stats.unknown += 1
            elif stars == 5:
                stats.fives += 1
                stats.five_pities.append(pity)
                # Past the guarantee: a count from before it began.
                ended.append(guarantee if guarantee and pity <= guarantee
                             else None)
                pity = 0
            elif stars == 4:
                stats.fours += 1
                stats.four_pities.append(four)
                four = 0
            # The Super Rare a pull gives is the one chosen, so it names
            # the rate-up of a pack that offers two.
            featured = pack_featured(pack)
            if featured is None and stars == 5:
                featured = skin_wearer(res_id)
            entry.pulls.append(Pull(
                pool=SKIN_POOL, number=number, at=at,
                res_id=res_id, stars=stars,
                pity=stats.five_pities[-1] if stars == 5 else pity,
                gacha_id=pack, featured=featured,
                outcome=DUPLICATE if i < len(dup) and dup[i] else None,
                source=record.get("from")))
    stats.pulls = number
    stats.pity_now, stats.four_now = toward, four
    stats.game_pity = _counted_on(counted, entry.pulls)
    if records:
        stats.first_at = _int(records[0].get("createAt"))
        stats.last_at = _int(records[-1].get("createAt"))
    if stats.five_pities:
        stats.avg_pity = sum(stats.five_pities) / len(stats.five_pities)
    if stats.four_pities:
        stats.four_avg = sum(stats.four_pities) / len(stats.four_pities)
    if len(chances) == 1:
        five, rare = next(iter(chances))
        if five:
            groups = {}
            for pulls, guarantee in zip(stats.five_pities, ended,
                                        strict=True):
                groups.setdefault(
                    (FLAT, five, guarantee) if guarantee else (FLAT, five),
                    []).append(pulls)
            stats.luck_groups = list(groups.items())
            stats.luckier_than = luckier_than_across(stats.luck_groups)
            # With no Super Rare yet, what the next one takes.
            each = [_flat_mean(five, guarantee)
                    for guarantee in ended or [sure]]
            stats.expected_pity = sum(each) / len(each)
        # A Super Rare does not reset the Rares' count, as a 5-star does
        # not reset a Rescue's 4-stars'.
        if rare:
            stats.four_expected = 1 / rare
    return entry


def _flat_mean(chance, guarantee=None):
    """How many pulls a hit takes on average at a flat `chance`, certain
    on pull `guarantee` where there is one."""
    if not guarantee:
        return 1 / chance
    return sum(n * p for n, p in enumerate(guarded_odds(chance, guarantee)))


def _counted_on(counted, pulls):
    """The game's count of the pulls since the last Super Rare
    (`card_skin/gacha_info`'s `pity_sr_count`, read at login), run on
    through the pulls made after it was read; None where it never was."""
    if not isinstance(counted, dict) or not isinstance(
            counted.get("count"), int):
        return None
    count = counted["count"]
    for pull in pulls:
        if pull.at > _int(counted.get("at")):
            count = 0 if pull.stars == 5 else count + 1
    return count


def _fifty_fifty(res_id, featured, guaranteed):
    """(outcome, guaranteed after) for one 5-star on a 50/50 banner.

    **After a lost 50/50 the next 5-star is the rate-up**, whichever
    banner it lands on -- so that one is known to be a guarantee even
    where the history no longer says which unit its banner featured.
    One the history shows was NOT the rate-up is reported as the loss it
    is rather than as the guarantee the rule promised: the disagreement
    is worth seeing.
    """
    if featured is not None and res_id != featured:
        return LOST, True
    if guaranteed:
        return GUARANTEED, False
    if featured is None:
        return UNKNOWN, None
    return (WON if guaranteed is False else RATE_UP), False


def _judge_freshness(entry, now):
    """Mark a pool whose game counters have moved past its history.

    **The counters, not the stamp.** The pity record's `updateAt` does
    not move on every pull -- a captured single pull ticked the counter
    and the record's `version` and left it where it was -- so the test
    that catches a pull is the game's count since the last 5-star, or
    since the last 4-star, disagreeing with what the history adds up
    to. Each is compared only where the history holds one such pull,
    since before it the history's count is only a floor. The stamp is
    still read: where it DOES move past the newest record, that is a
    pull too.

    Only a pool whose list has been read at least once, or pulled on
    while capturing: a banner family nobody has opened -- a finished
    beginner selection, say -- may have no screen left to open, and
    asking for it would never stop. One pulled on has a screen, and a
    player who captures every pull may never open the list at all.

    `read_at` is the addon's local time, as `datetime.now()` wrote it,
    so it is read back as local time.
    """
    stats = entry.stats
    if not stats.read_at and not any(pull.source == "pull"
                                     for pull in entry.pulls):
        return
    counted = (
        (stats.fives and stats.game_pity is not None
         and stats.game_pity != stats.pity_now)
        or (stats.fours and stats.game_four is not None
            and stats.game_four != stats.four_now))
    try:
        read = datetime.fromisoformat(stats.read_at).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        read = None
    # **Not a stamp the last read explains.** Opening a banner's
    # Probability Info re-stamps the record with no pull made, and a
    # read of the records goes through that screen -- so the read
    # itself moved a stamp that lands before it.
    stamped = bool(
        stats.game_updated
        and now - stats.game_updated <= GAME_KEEPS_DAYS * 86400
        and stats.game_updated > (stats.last_at or 0) + BEHIND_SLACK
        and (read is None or stats.game_updated > read + BEHIND_SLACK))
    stats.behind = bool(counted or stamped)
    stats.urgent = bool(stats.behind and read is not None
                        and now - read > URGENT_AFTER_DAYS * 86400)


# -------------------------------------------------------- across pools

PRISM_POOL = "card_factor"

# How many pulls in a row a streak counts 5-stars over: any run of that
# many consecutive pulls in one pool, not only a single 10-pull.
STREAK_PULLS = 10

# The outcomes that were the rate-up unit.
RATE_UP_OUTCOMES = frozenset({WON, GUARANTEED, RATE_UP})


def across_pools(history):
    """The figures the pools add up to together. See `Overall`.

    **A record is every pull that ties for it**, oldest first: a list
    of `Standout`s, empty where there is nothing to hold one. Records
    rest on the same pulls the averages do -- a history that starts
    mid-cycle does not know its first 5-star's pity, so that 5-star is
    never the fastest or the slowest.
    """
    overall = Overall()
    pools = history.ordered()
    others = [e for e in pools if e.pool not in (PRISM_POOL, SKIN_POOL)]
    prism = [e for e in pools if e.pool == PRISM_POOL]
    skins = [e for e in pools if e.pool == SKIN_POOL]

    groups = {e.pool: _luck_groups(e, history) for e in pools}
    overall.luck_without_prism = luckier_than_across(
        [g for e in others for g in groups[e.pool]])
    overall.luck_with_prism = luckier_than_across(
        [g for e in others + prism for g in groups[e.pool]])
    overall.luck_with_skins = luckier_than_across(
        [g for held in groups.values() for g in held])
    overall.pulls_without_prism = sum(len(e.pulls) for e in others)

    trials = []
    costs = []                       # (pulls, the rate-up 5-star, expected)
    for entry in pools:
        if entry.stats.won is None:
            continue
        rates = _pool_rates(entry.pool, history.rates)
        chance = fifty_chance(rates)
        trials += [(chance, pull.outcome == WON) for pull in entry.pulls
                   if pull.outcome in (WON, LOST)]
        expected = None
        if schedule_matches(rates):
            expected = pulls_per_five(base_rate(rates)) * (2 - chance)
        costs += [(n, pull, expected) for n, pull in _rate_up_costs(entry)]
    if trials:
        overall.fifty_won = sum(1 for _p, won in trials if won)
        overall.fifty_lost = len(trials) - overall.fifty_won
        overall.fifty_luck = won_fewer([p for p, _won in trials],
                                       overall.fifty_won)
    if costs:
        overall.rate_up_avg = sum(n for n, _p, _e in costs) / len(costs)
        if all(e is not None for _n, _p, e in costs):
            overall.rate_up_expected = sum(
                e for _n, _p, e in costs) / len(costs)
        rate_ups = [(n, pull) for n, pull, _e in costs]
        overall.fastest_rate_up = _records(rate_ups, fastest=True)
        overall.slowest_rate_up = _records(rate_ups, fastest=False)

    for entries, fast, slow, streak in (
            (others, "fastest", "slowest", "streak"),
            (prism, "prism_fastest", "prism_slowest", "prism_streak"),
            (skins, "skin_fastest", "skin_slowest", "skin_streak")):
        fives = [(pull.pity, pull) for e in entries
                 for pull in _complete_fives(e)]
        setattr(overall, fast, _records(fives, fastest=True))
        setattr(overall, slow, _records(fives, fastest=False))
        setattr(overall, streak, _best_streaks(entries))
    return overall


def _complete_fives(entry):
    """A pool's 5-star pulls whose pity is a whole cycle."""
    fives = [pull for pull in entry.pulls if pull.stars == 5]
    return fives[1:] if entry.stats.first_partial else fives


def _luck_groups(entry, history):
    """The pool's `(base, pities)` for `luckier_than_across`: one for a
    Rescue family, none where its luck cannot be drawn -- see
    `schedule_matches` -- and the Card Skin Packs' own."""
    if entry.pool == SKIN_POOL:
        return entry.stats.luck_groups or []
    pities = [pull.pity for pull in _complete_fives(entry)]
    rates = _pool_rates(entry.pool, history.rates)
    if not pities or not schedule_matches(rates):
        return []
    return [(base_rate(rates), pities)]


def _rate_up_costs(entry):
    """`(pulls, pull)` for each rate-up 5-star: the pulls since the one
    before it, a lost 50/50 included -- what that unit cost.

    Only where the start is known: the pool's first pull, where the
    history reaches back to it, or the rate-up before. A 5-star whose
    outcome nobody knows may have been the rate-up, so the next one's
    cost is not known either.
    """
    since = None if entry.stats.first_partial else 0
    for pull in entry.pulls:
        if since is not None:
            since += 1
        if pull.stars != 5:
            continue
        if pull.outcome in RATE_UP_OUTCOMES:
            if since is not None:
                yield since, pull
            since = 0
        elif pull.outcome != LOST:
            since = None


def _when(pull):
    """Oldest-first order: the pull's second, then its place in its
    pool, which is what orders the pulls of one 10-pull."""
    return pull.at or 0, pull.number or 0


def _records(candidates, fastest):
    """Every `(pulls, pull)` at the fewest or the most pulls, oldest
    first. Empty where there is no candidate."""
    if not candidates:
        return []
    best = (min if fastest else max)(n for n, _pull in candidates)
    tied = sorted((pull for n, pull in candidates if n == best), key=_when)
    return [Standout(best, [pull]) for pull in tied]


def _best_streaks(entries):
    """Every run of `STREAK_PULLS` pulls in a row on one pool holding
    the most 5-stars, oldest first by the run's last 5-star. A run is
    read from each 5-star forward, so each holds a different set of
    them. Empty where there is no 5-star."""
    runs = []
    for entry in entries:
        at = [i for i, pull in enumerate(entry.pulls) if pull.stars == 5]
        for k, start in enumerate(at):
            runs.append([entry.pulls[i] for i in at[k:]
                         if i - start < STREAK_PULLS])
    if not runs:
        return []
    most = max(len(run) for run in runs)
    tied = sorted((run for run in runs if len(run) == most),
                  key=lambda run: _when(run[-1]))
    return [Standout(most, run) for run in tied]
