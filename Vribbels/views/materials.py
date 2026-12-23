"""What the tab shows, without a toolkit.
"""

import math
from collections.abc import Sequence
from typing import NamedTuple
from game_data import (
    CHARACTER_EXP_TABLE,
    COMBATANT_PROMOTION,
    EXP_MATERIALS,
    GROWTH_STONES,
    PARTNER_EXP_TABLE,
    PARTNER_PROMOTION,
)


# Where each column's checkbox state is kept, by the column's own key.
# NOT `combatants_show_missing`, which the Combatants tab's checkbox
# already owns -- sharing it would tie two unrelated switches together.
#
# One key per column rather than one for all three: a column's generic
# stands in for that column's bottom tier and nothing else, so the
# three switches answer three separate questions.
def include_generic_key(column_key):
    return f"materials_include_generic_{column_key}"

# The six classes, in the order the game lists them. NOT the order of
# their res_id group digits, which runs Striker, Vanguard, Hunter,
# Ranger, Psionic, Controller -- Hunter and Ranger swap.
CLASS_ORDER = ("Striker", "Vanguard", "Ranger", "Hunter", "Psionic",
               "Controller")
ELEMENT_ORDER = ("Passion", "Order", "Instinct", "Void", "Justice")

# What each tier of a PROMOTION family is worth in bottom-tier
# equivalents. Keyed by tier word, because the three families spell
# their middle tier differently.
TIER_WEIGHTS = {"Premium": 9, "Great": 3, "Advanced": 3, "Common": 1}

# What one EXP material is worth. The game states these by RARITY --
# Common 100, Rare 500, Legendary 2000 -- and `TIER_RARITY` is what
# pairs those words with the tiers named here.
EXP_PER_TIER = {"Basic": 100, "Advanced": 500, "Premium": 2000}

# The same in bottom-tier equivalents, which is what every figure on
# the tab counts in. SEPARATE from `TIER_WEIGHTS` and not a rewording
# of it: `Premium` is worth nine of its family's bottom tier on a
# promotion row and twenty on an EXP row, so one table keyed by tier
# word would price one of the two wrong and nothing would say so.
EXP_WEIGHTS = {tier: exp // EXP_PER_TIER["Basic"]
               for tier, exp in EXP_PER_TIER.items()}

# The Common-equivalent cost of taking one Element's potential nodes to
# each of three levels. The rows read as increasing ambition, so each
# denominator is larger than the one above it and the same total scores
# lower against each in turn.
#
# (label, cost). The label ends in the colon the column is aligned on.
STONE_TARGETS = (
    ("Max best:", 2887),
    ("+Neutral:", 3178),
    ("+Node 5.1 & 5.2:", 3682),
)

TOTAL_LABEL = "Total:"

# The Common-equivalent cost of PROMOTING one Combatant or Partner far
# enough to raise its level ceiling. `Level 50:` here reads "unlock the
# ability to level to 50" and prices Manuals or Certificates; the cost
# of the levelling itself is the EXP row's, below.
#
# (label, cost). **A cost of None is a figure nobody has priced yet**:
# the row is built and reads `-` until one is given, rather than being
# left out and having to be threaded back through the layout later.
PROMOTION_TARGETS = (("Level 50:", 293), ("Level 60:", 617))


def _exp_targets(table, levels):
    """(label, cost) per level, in bottom-tier EXP materials.

    Derived from the exp table rather than stated: the cost of taking
    one Combatant or Partner to a level IS that level's cumulative exp,
    and the only conversion is what the bottom tier is worth. So a
    corrected checkpoint moves the target with it.

    Rounded UP, no material being divisible. A level the table does not
    document costs None so that the tab still builds; that reads as an
    unpriced target when it means the level does not exist for this
    kind, so `check_materials_targets` names any column relying on it.
    """
    per = EXP_PER_TIER["Basic"]
    by_level = {level: exp for exp, level in table}
    return tuple(
        (f"Level {level}:",
         -(-by_level[level] // per) if level in by_level else None)
        for level in levels
    )


class _LiveExpTargets(Sequence):
    """`_exp_targets` of `table`, worked out each time it is read.

    This machine's game client read replaces the exp tables' contents
    at launch (`game_client.use`), after this module has loaded, so a
    tuple worked out here would keep pricing the table as shipped.
    """

    def __init__(self, table, levels):
        self._table, self._levels = table, levels

    def __len__(self):
        return len(self._levels)

    def __getitem__(self, index):
        return _exp_targets(self._table, self._levels)[index]


# **A Partner has no level 61.** The row exists for Combatants because
# `CHARACTER_EXP_TABLE` documents a level-61 checkpoint, and is absent
# for Partners because `PARTNER_EXP_TABLE` ends at 60.
COMBATANT_EXP_TARGETS = _LiveExpTargets(CHARACTER_EXP_TABLE, (50, 60, 61))
PARTNER_EXP_TARGETS = _LiveExpTargets(PARTNER_EXP_TABLE, (50, 60))


# The ADVANCED potential materials, left to right as the row draws
# them: Eye of Wailing Prodigal, Shards of Condemnation, Undetermined
# Ego Crystal. Each levels a node without being a Growth Stone.
ADVANCED_ITEMS = (3110001, 3110004, 3000003)
ADVANCED_LABEL = "Advanced"

# (label, one cost per item above, in that order) for each target.
#
# **A row states what THAT STEP alone costs.** What the row reports is
# the running total from the top down -- see `advanced_costs` -- since
# reaching `+Node 5.2` means having paid for everything above it.
#
# `None` is a step needing none of that item. It adds nothing to the
# running total, and is not the same as an unpriced figure: every step
# here is priced.
#
# The three items never mix. Each column accumulates its OWN item and
# is read against that item's own stock, because none of the three
# substitutes for another and the column's Potential Disk substitutes
# for none of them.
ADVANCED_TARGETS = (
    ("Best:", (4, 6, 2)),
    ("+Neut:", (8, None, None)),
    ("+5.1:", (None, 2, None)),
    ("+5.2:", (4, 2, None)),
)


def advanced_costs():
    """`ADVANCED_TARGETS` with each item's costs accumulated downward.

    Per ITEM and never across them: a column's running total is its own
    item's, so `+Node 5.2` reads what that item costs to reach node 5.2
    having already paid for everything above.

    A running total of 0 means the item is not wanted up to there at
    all, which the row reads as `-` -- there is no ratio to take.
    """
    running = [0] * len(ADVANCED_ITEMS)
    out = []
    for label, costs in ADVANCED_TARGETS:
        running = [total + (cost or 0)
                   for total, cost in zip(running, costs, strict=True)]
        out.append((label, tuple(running)))
    return tuple(out)


def _gacha_tag(label):
    """The Text tag one gacha label's tooltip is bound to.

    Derived from the label rather than listed, so a target added to
    `GACHA_TARGETS` carries its tooltip with it.
    """
    return "tip_" + label.strip(":").replace(" ", "_").lower()


def _module_buckets(expiries, now):
    """How many copies fall in each of `MODULE_BUCKETS`, and none twice.

    A copy is counted in the FIRST window it falls inside, so the
    counts sum to what is held. One already past its expiry lands in
    the soonest window, which is where a copy needing attention
    belongs.
    """
    counts = [0] * len(MODULE_BUCKETS)
    for end in expiries:
        hours = (end - now) / 3600
        for index, (limit, _caption) in enumerate(MODULE_BUCKETS):
            if limit is None or hours < limit:
                counts[index] += 1
                break
    return counts


def reset_caption(hours):
    """What a reset-keyed caption says with `hours` left, and its colour.

    `("", None)` outside the last window: the caption is absent rather
    than blank, so an icon three days from the reset draws as any other
    icon does.

    The hours are rounded UP inside the last window, `<7h!` meaning
    fewer than seven remain. Rounding down would promise an hour that
    is already spent.
    """
    for limit, words, colour in RESET_CAPTIONS:
        if hours < limit:
            return words or f"<{math.ceil(hours)}h!", colour
    return "", None


def gacha_pulls(quantities):
    """What the gacha currencies come to in PULLS.

    Each item's holding buys whole pulls on its own before the two are
    added: 159 Crystals and one Anchor is one pull, not one and a bit,
    because a part-paid pull buys nothing.
    """
    return sum(quantities.get(res_id, 0) // per
               for res_id, per in zip(GACHA_ITEMS, GACHA_PER_PULL, strict=True))


def _rounded_percent(part, whole):
    """`part` as a percentage of `whole`, half away from zero.

    Python's own `round` goes to even, which reports 50.5 as 50 and
    51.5 as 52 -- a spreadsheet takes both up, and these figures are
    read beside one.
    """
    return int(100 * part / whole + 0.5) if whole else 0


# What a reserved tile is drawn as: a rarity plate with nothing on it.
# UNCOMMON because no item table prices anything at that rarity, so a
# plate in it cannot be read as a real item whose icon failed to load.
RESERVED_RARITY = "Uncommon"

# The gacha currencies, left to right beside their figures, under the
# Growth Stones column's Advanced row. **The figures count the first two
# alone**: the targets are a Combatant's, and the Shortwave Capture
# Anchor pulls on Partner Rate-Up banners only, so its tile says what is
# held and no more.
GACHA_ITEMS = (2000004, 2000010)
PARTNER_ANCHOR = 2000058
GACHA_LABEL = "Gacha Pulls"

# What one pull costs in each, same order. An Anchor IS a pull;
# Crystals buy whole ones, so each item's share floors before they are
# added -- 159 Crystals and an Anchor is one pull, not one and a bit.
GACHA_PER_PULL = (160, 1)

# (label, pulls it takes, what its tooltip says). The figure is the
# share of that many pulls the holdings cover.
GACHA_TARGETS = (
    ("Decent luck:", 64, "64 pulls and win the 50/50"),
    ("Poor luck:", 128, "128 pulls"),
)

# The rows whose figure is COLOURED by how far it has got. One per
# block, and the most ambitious one in it: the others are steps on the
# way and a colour on each would be a column of traffic lights.
SHARE_COLOURED = ("Level 60:", "+Neutral:", "+Neut:", "Poor luck:")

# The bands, and what each is drawn in. Read top down: the first whose
# floor the share reaches wins. Green is a target already covered.
SHARE_BANDS = ((100, "share_full"), (50, "share_part"), (0, "share_none"))
SHARE_COLOURS = {"share_full": "green", "share_part": "yellow",
                 "share_none": "red"}

# The reserved column, top to bottom. `None` is a row still reserved,
# which draws the plate alone.
RESERVED_ITEMS = (2000001, 2000027, 2000036, None)


def _share_state(label, value):
    """Which band one figure falls in, or None.

    None for a row that takes no colour, for a figure that is the
    no-data dash, and for anything that is not a percentage -- the
    totals line is a bare count and means nothing as a share.
    """
    if label not in SHARE_COLOURED:
        return None
    text = str(value).strip()
    if not text.endswith("%"):
        return None
    try:
        share = int(text[:-1])
    except ValueError:
        return None
    for floor, state in SHARE_BANDS:
        if share >= floor:
            return state
    return SHARE_BANDS[-1][1]

# Which of them count down to the WEEKLY RESET, and the holding at or
# below which that caption stays away. Nothing in a snapshot dates
# these -- weekly stock is spent against a deadline the clock knows --
# so `weekly_reset` is the whole of what they are read against.
#
# (res_id, floor). The floor is what makes the caption worth showing:
# a Card nobody holds cannot be spent, and Reason is spent in sevens.
RESET_ITEMS = ((2000027, 0), (2000036, 6))

# What such a caption says with that many hours left, and the colour it
# says it in. The FIRST window the countdown is under wins; past the
# last there is no caption at all, a reset three days out not being
# news.
#
# (hours, words, colour). Words of None count the hours into the
# caption instead, which is the only window where an hour matters.
RESET_CAPTIONS = (
    (24, None, "red"),
    (48, "<2 days", "orange"),
    (72, "<3 days", None),
)

# The module windows worth a colour, by caption, and only where a copy
# actually falls in one: an empty window is not urgent.
MODULE_URGENT = {"<24h!": "red", "<2 days": "orange"}

# How long the clock-dependent icons may go unredrawn. The wake is
# aimed at the countdown's next whole hour rather than polled, and
# these two bound it -- the floor against a clock that jumps, the
# ceiling so that a module copy crossing a window is at worst this
# stale. Seconds.
TICK_FLOOR = 60
TICK_CEILING = 3600

# Under them, the Command Delegation Module split by how soon a copy
# expires, every length of module counted together. **The windows do
# not overlap**: a copy is counted in the first it falls inside and no
# other, so the four rows sum to what is held rather than each
# containing the ones above it.
#
# (hours, caption), the last taking everything past the one before it.
# The caption is drawn over the icon's top-left corner, on the 14-day
# module's art: `MODULE_ITEM` names the art, not what is counted.
MODULE_ITEM = 3920026
MODULE_BUCKETS = (
    (24, "<24h!"),
    (48, "<2 days"),
    (72, "<3 days"),
    (None, "3+ days"),
)


class Column(NamedTuple):
    """One column of the tab.

    `targets` prices this column's PROMOTION rows; `levelling` is the
    extra row under the generic -- the EXP material for that column's
    kind, with its own tiers and its own targets, since the two answer
    different questions about the same level number. Empty for a
    column with no such material.

    `advanced` is a row whose figures are THREE columns wide -- one
    per item beside it, each held against its own stock. `gacha` is a
    row of currencies whose figures count PULLS rather than the items
    themselves.
    """
    key: str
    title: str
    names: tuple
    table: dict
    tiers: tuple
    generic: int
    targets: tuple
    levelling: tuple = ()
    advanced: tuple = ()
    gacha: tuple = ()


COLUMNS = (
    Column("combatant", "Combatant Upgrade Material", CLASS_ORDER,
           COMBATANT_PROMOTION, ("Premium", "Advanced", "Common"),
           2100001, PROMOTION_TARGETS,
           ("Battle Memory", EXP_MATERIALS, "Combatant",
            ("Premium", "Advanced", "Basic"), COMBATANT_EXP_TARGETS)),
    Column("partner", "Partner Upgrade Material", CLASS_ORDER,
           PARTNER_PROMOTION, ("Premium", "Advanced", "Common"),
           2100002, PROMOTION_TARGETS,
           ("Support Data", EXP_MATERIALS, "Partner",
            ("Premium", "Advanced", "Basic"), PARTNER_EXP_TARGETS)),
    # No PROMOTION_TARGETS here: a level is a Combatant's or a
    # Partner's, and a potential node has none.
    Column("stones", "Potential Growth Stones", ELEMENT_ORDER,
           GROWTH_STONES, ("Premium", "Great", "Common"),
           2100003, STONE_TARGETS, advanced=ADVANCED_ITEMS,
           gacha=(*GACHA_ITEMS, PARTNER_ANCHOR)),
)

# What a figure reads before any snapshot has been loaded.
NO_DATA = "-"


def res_id_for(table, group, tier):
    """A table's id for one group and tier, or None."""
    for res_id, row in table.items():
        if row[0] == group and row[1] == tier:
            return res_id
    return None


def row_figures(quantities, targets, table, group, tiers, weights,
                generic=None):
    """A row's figure lines, (label, values): its tiers priced in
    bottom-tier equivalents and summed, plus the column's `generic`
    item where the row takes it and the checkbox asks, then the total
    against each target.

    An unpriced target reads `NO_DATA`: a percentage of a cost nobody
    has given is a number with nothing behind it."""
    total = 0
    for tier in tiers:
        res_id = res_id_for(table, group, tier)
        if res_id is not None:
            total += weights.get(tier, 1) * quantities.get(res_id, 0)
    if generic is not None:
        total += quantities.get(generic, 0)
    return [(TOTAL_LABEL, (str(total),)),
            *((label, (NO_DATA if not cost else f"{100 * total // cost}%",))
              for label, cost in targets)]


def gacha_figures(quantities):
    """The gacha block's lines, in PULLS -- see `gacha_pulls`."""
    pulls = gacha_pulls(quantities)
    return [(TOTAL_LABEL, (str(pulls),)),
            *((label, (f"{_rounded_percent(pulls, needed)}%",))
              for label, needed, _tip in GACHA_TARGETS)]


def advanced_figures(quantities, res_ids):
    """The Advanced row's lines: each item against its OWN stock and
    the cost ACCUMULATED down its own column. Nothing crosses between
    items: a total across them would price a swap that cannot be
    made."""
    return [(label, tuple(
        NO_DATA if not cost
        else f"{100 * quantities.get(res_id, 0) // cost}%"
        for res_id, cost in zip(res_ids, costs, strict=True)))
        for label, costs in advanced_costs()]


def module_colour(caption, held):
    """The colour name a module window's caption takes, or None: only
    an urgent window with copies in it."""
    return MODULE_URGENT.get(caption) if held else None


def reset_words(held, floor, hours_left):
    """(caption, colour name or None) over a weekly item's icon. Under
    the floor there is nothing to spend before the reset, so the
    countdown is not news and no caption is drawn at all."""
    return ("", None) if held <= floor else reset_caption(hours_left)
