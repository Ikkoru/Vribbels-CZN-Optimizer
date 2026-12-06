"""What the tab shows, without a toolkit.
"""

from datetime import datetime
import gacha_history as gh
import stats_history as sh
from game_data.constants import RARITY_COLORS
HELP_TEXT = (
    "Important! The game erases records that are older than about half "
    "a year! You can import hub-czn's Export JSON.\n"
    "To use: Start a capture. In game open each banner's Probability "
    "Info > Rescue Records. Page through to the last page! Do this for "
    "each banner: they are separate!"
)

# (label, the rarities it shows). None shows everything.
FILTERS = (("All pulls", None), ("4★ and 5★", {4, 5}),
           ("5★ only", {5}))

def _unit_names():
    """Every name a unit column can show, for sizing one."""
    from game_data import CHARACTERS, PARTNERS
    return [unit["name"] for table in (CHARACTERS, PARTNERS)
            for unit in table.values()
            if isinstance(unit, dict) and unit.get("name")] + ["#99999"]

# Row colours by rarity. A unit's stars index the rarity table
# directly -- 5 Mythic, 4 Legendary, 3 Rare. A unit neither the game's
# rate lists nor the tables know is drawn loudly, in a colour no
# rarity has: its pity, and every pity after it, rest on nobody
# knowing whether it was a 5-star.
STAR_COLOURS = {stars: RARITY_COLORS[stars] for stars in (5, 4, 3)}
UNKNOWN_COLOUR = "red"

NO_VALUE = "-"

# A banner type the game has newer pulls for is drawn orange, and red
# where its records were last read more than `URGENT_AFTER_DAYS` ago --
# the pulls it is missing may be halfway to the game erasing them. A
# line at the toolbar's right end says what each colour means. A
# coloured row rather than words in `Last read`: at this tab's column
# inset, the width those words took was what kept the two lists from
# fitting the default window.
BEHIND_TAG = "behind"
URGENT_TAG = "urgent"
BEHIND_NOTE = "Orange banners have unread pulls"
# A banner whose records were read without reaching the ones kept is
# drawn the same orange: the pulls between are as unread.
GAP_NOTE = ("Orange banners may be missing pulls: their Rescue Records "
            "were read without reaching the ones kept. Scroll them back "
            "further.")
URGENT_NOTE = ("⚠ Red banners were last read over %d days ago.\n"
               "Read them NOW, before the game erases their history!"
               % gh.URGENT_AFTER_DAYS)

# The figures across banners, under the Banners list: (figure, value,
# units, date) rows in three sections, each opened by a bold heading.
# `gh.Overall` says why the Prism Module is kept apart.
#
# **A Text, not a list**, because these are label rows: rows sit
# `label row -> label row` apart and a heading further from the row
# above it, where a Treeview's rows are all one height and nothing
# reaches between them. The columns are TAB STOPS, measured from what
# the sheet holds and each only from the rows with something after it:
# a luck row's long value has nothing beside it, so it does not push
# the units column out.
OVERALL_TITLE = "Overall Gacha Stats"
WITHOUT_PRISM = "Combatant & Partner banners"
PRISM_ONLY = "Prism Module"
WITH_PRISM = "+Prism Module"
WITH_SKINS = "+Card Skins"
SKINS_ONLY = gh.SKIN_LABEL
# Beside the Card Skin Packs' heading, as a standings title's note: what
# to open in game to fill their records.
SKINS_NOTE = "Shop > Lumina Theater > Probability Info > Pack Purchase History"
STREAK = "Most 5★ in %d pulls"

# Under it, the account's standings: three lists with a column per
# season, newest first, and the rows' names held still at the left --
# the Great Rift's up to the Banners list's width, then the Full-Scale
# Offensive's and the Sortie's side by side at the window's foot, each
# showing as many seasons as the other (`_share`). The
# tables are `sh.sortie_table`, `sh.rift_table` and `sh.offensive_table`,
# over the loaded snapshot's ranking history and whatever
# `stats_history.py` read out of the captures from before snapshots
# kept it.
#
# **A list grows a column a season and stops at its room**, past which
# its seasons scroll sideways. Held at its room instead, a list of two
# seasons is mostly empty heading, with a scrollbar under it that has
# nothing to scroll.
SORTIE_TITLE = "Sortie Stats"
RIFT_TITLE = "Great Rift Stats"
OFFENSIVE_TITLE = "Full-Scale Offensive Stats"
# Beside each title: what to open in game to fill the list.
SORTIE_NOTE = ("Start a capture. Open Sortie. Press Hardcore Rankings, "
               "then Previous Sortie Ranking.")
RIFT_NOTE = ("Start a capture. Go to the Great Rift. Open Merit Ranking. "
             "Press each division.")
OFFENSIVE_NOTE = "Start a capture. Open the Full-Scale Offensive."
# A Great Rift division's row, in the division's colour -- lightened
# where the plain one reads dim on this background.
DIVISION_COLOURS = {"Master": "#ee62c0", "Diamond": "#b998fa",
                    "Platinum": "#bbddaa", "Gold": "#f5d7a2",
                    "Silver": "#6cb6f0", "Bronze": "#d68c79"}
DIVISION_TAG = "division_%s"
# The heading over the rows' names, which says what the columns are.
SEASON_HEADING = "Season"
# A row's tip, by the row's name: the score each star of an Offensive
# stage asks for, once, on the first stage's row.
ROW_TIPS = {sh.OFFENSIVE_ROWS[-sh.OFFENSIVE_STAGES]: "\n".join(
    "%s %s Score" % (sh.STARS % stars, format(score, ","))
    for stars, score in sh.OFFENSIVE_STAR_SCORES)}
# What underlines a row's name where it has a tip: the mark
# `Tooltip.mark` gives a widget, on a row.
TIP_TAG = "tipped"


class Beside:
    """One line of the gacha sheet holding several sections' lines side
    by side: `parts`, each a heading's string or a row's fields. The
    first keeps the sheet's stops; each after it starts past the one
    before, on stops the line carries itself, and a run of these lines
    is laid out together (`GachaHistoryTab._overall_layout`)."""

    def __init__(self, *parts):
        self.parts = parts

    @property
    def left(self):
        return self.parts[0]


class Paired:
    """A line of the gacha sheet with a part in its second column as
    well: `left` any line, `right` a heading, a `Noted` heading or a
    row's fields. The second column holds the Prism Module's records on
    the Combatant & Partner banners' first lines and the Card Skin
    Packs' on their last. It starts `right_width` short of the sheet's
    room, at a width measured once (`_right_width`)."""

    def __init__(self, left, right):
        self.left, self.right = left, right


def _paired(rows, top, bottom):
    """`rows` with `top`'s parts paired onto the first of them and
    `bottom`'s onto the last, line for line, so the second column starts
    and ends on the first column's lines. A block that would overlap the
    one above it starts under it instead, and a part past the last row
    is left out."""
    first = max(len(top), len(rows) - len(bottom))
    right = dict(enumerate(top))
    right.update({first + n: part for n, part in enumerate(bottom)})
    return tuple(Paired(row, right[n]) if n in right else row
                 for n, row in enumerate(rows))


def _left(row):
    """A line's first-column part: itself unless it is `Paired`."""
    return row.left if isinstance(row, Paired) else row


class Noted:
    """A heading of the gacha sheet with a note beside it, in a
    standings title's note's colour and gap: `NOTE_TAG`, `NOTE_GAP`."""

    def __init__(self, heading, note):
        self.heading, self.note = heading, note


def _heading(part):
    """Whether a sheet part is a heading, noted or not."""
    return isinstance(part, (str, Noted))


def _stars(stars):
    return "%d★" % stars if stars else "?"


def _number(value, digits=1):
    return NO_VALUE if value is None else "%.*f" % (digits, value)


def _when(epoch):
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M")


def _rank(luckier):
    return gh.luck_rank(luckier) or NO_VALUE


def _standout(records, streak=False):
    """(value, units, date, units, date, ...) for one of `gh.Overall`'s
    records: its value once, then a pair for every tie, oldest first. A
    streak counts 5-stars; the rest count pulls. A date is its last
    5-star's, when the record was set."""
    if not records:
        return (NO_VALUE,)
    count = records[0].count
    value = str(count) if streak else "%d pull%s" % (
        count, "" if count == 1 else "s")
    pairs = ()
    for record in records:
        day = datetime.fromtimestamp(record.pulls[-1].at).strftime(
            "%Y-%m-%d")
        pairs += (_units(record.pulls), day)
    return (value,) + pairs


def _units(pulls):
    """`Diana x2, Heidemarie`: each unit once, in the order it first
    came, counted where it came more than once."""
    counts = {}
    for pull in pulls:
        name = gh.unit_name(gh.skin_wearer(pull.res_id)
                            if pull.pool == gh.SKIN_POOL else pull.res_id)
        counts[name] = counts.get(name, 0) + 1
    return ", ".join(name if n == 1 else "%s x%d" % (name, n)
                     for name, n in counts.items())


READ_FAILED = "The history could not be read: %s"
NO_HISTORY = "No history yet"
KEPT = "%s pulls kept"
PULLS_TITLE = "Pulls"
PULLS_OF = "Pulls: %s"
NOTHING_TO_EXPORT = "There is no history to export yet."


def shown_pools(history):
    """Families with pulls, and families whose records have been
    opened -- one never opened and never pulled on is nothing to
    show."""
    if history is None:
        return []
    return [pool for pool in history.ordered()
            if pool.pulls or pool.stats.read_at]


def status(history):
    """(words, colour name) for the status line of a history read."""
    notes = history.notes
    if notes:
        # Yellow, not red: red is the urgent banners' colour.
        return "; ".join(notes), "yellow"
    if any(pool.stats.behind or pool.stats.gap
           for pool in shown_pools(history)):
        # The pull count gives way to the warnings, which keeps the
        # toolbar within the help text's height.
        return "", "fg_dim"
    if history.total:
        return KEPT % format(history.total, ","), "fg_dim"
    return NO_HISTORY, "fg_dim"


def warnings(pools):
    """(urgent, behind, gap) lines the shown banners call for, each ""
    where none does."""
    return (URGENT_NOTE if any(p.stats.urgent for p in pools) else "",
            BEHIND_NOTE if any(p.stats.behind and not p.stats.urgent
                               for p in pools) else "",
            GAP_NOTE if any(p.stats.gap and not p.stats.urgent
                            for p in pools) else "")


def spaced(values):
    """A row's values with the empty spacer cells between them."""
    out = []
    for index, value in enumerate(values):
        if index:
            out.append("")
        out.append(value)
    return tuple(out)


def star_tag(stars):
    return "stars_%s" % (stars or "unknown")


def summary_tags(pool):
    if pool.stats.urgent:
        return (URGENT_TAG,)
    if pool.stats.behind or pool.stats.gap:
        return (BEHIND_TAG,)
    return ()


def summary_row(pool):
    s = pool.stats
    fifty = NO_VALUE
    if s.won is not None and (s.won or s.lost):
        fifty = "%d of %d" % (s.won, s.won + s.lost)
    pity = s.game_pity if s.game_pity is not None else s.pity_now
    read = NO_VALUE
    if s.read_at:
        read = s.read_at.replace("T", " ")[:16]
    return (pool.label, format(s.pulls, ","), s.fives,
            _number(s.avg_pity), _number(s.expected_pity),
            gh.luck_rank(s.luckier_than) or NO_VALUE,
            fifty, s.fours, _number(s.four_avg), pity, read)


def overall_rows(history):
    """The Overall Gacha Stats sheet, top to bottom: a section's name
    as a bare string, every other row (figure, value), a record's
    followed by a (units, date) pair for each tie, and a line holding
    two of those side by side a `Beside`."""
    o = history.overall if history is not None else gh.Overall()
    # The 50/50s' luck stands in the column the pulls' luck does.
    fifty = (NO_VALUE,)
    if o.fifty_won or o.fifty_lost:
        fifty = ("%d of %d" % (o.fifty_won, o.fifty_won + o.fifty_lost),)
        if o.fifty_luck is not None:
            fifty += (gh.luck_rank(o.fifty_luck),)
    per = NO_VALUE
    if o.rate_up_avg is not None:
        per = _number(o.rate_up_avg)
        if o.rate_up_expected is not None:
            per += " (expected avg %s)" % _number(o.rate_up_expected)
    streak = STREAK % gh.STREAK_PULLS
    return _paired((
        # The wider sections are a heading and a luck each, which sit
        # beside the first section's rather than a section down.
        Beside(WITHOUT_PRISM, WITH_PRISM, WITH_SKINS),
        Beside(("Pulls", format(o.pulls_without_prism, ","),
                _rank(o.luck_without_prism)),
               ("Luck", _rank(o.luck_with_prism)),
               ("Luck", _rank(o.luck_with_skins))),
        ("50/50s won",) + fifty,
        ("Rate-Up pulls avg", per),
        ("Fastest 5★",) + _standout(o.fastest),
        ("Slowest 5★",) + _standout(o.slowest),
        ("Fastest rate-up",) + _standout(o.fastest_rate_up),
        ("Slowest rate-up",) + _standout(o.slowest_rate_up),
        (streak,) + _standout(o.streak, streak=True),
    ), (
        # The second column: the Prism Module's records at the top,
        # the Card Skin Packs' at the foot, a Super Rare as a 5-star.
        PRISM_ONLY,
        ("Fastest 5★",) + _standout(o.prism_fastest),
        ("Slowest 5★",) + _standout(o.prism_slowest),
        (streak,) + _standout(o.prism_streak, streak=True),
    ), (
        Noted(SKINS_ONLY, SKINS_NOTE),
        ("Fastest 5★",) + _standout(o.skin_fastest),
        ("Slowest 5★",) + _standout(o.skin_slowest),
        (streak,) + _standout(o.skin_streak, streak=True),
    ))


def division_tags(rows):
    """Each standings row's tags: a division's row takes its colour in
    both lists, name and seasons alike."""
    return [(DIVISION_TAG % sh.RIFT_DIVISION_ROWS[name],)
            if name in sh.RIFT_DIVISION_ROWS else () for name in rows]


def label_tags(name, tags):
    """A standings row name's tags: its division's, and the tip's
    underline where it has a tip."""
    return tags + ((TIP_TAG,) if name in ROW_TIPS else ())


def standings_columns(rows, columns):
    """The seasons' (heading, cells), or one empty column where nothing
    is read, so the list still reads as a table."""
    return columns or [(NO_VALUE, [None] * len(rows))]


def standings_values(columns, row):
    """Row `row`'s cells across the seasons, unread ones as
    `NO_VALUE`."""
    return [cells[row] or NO_VALUE for _heading, cells in columns]


def pulls_title(pool):
    return PULLS_TITLE if pool is None else PULLS_OF % pool.label


def pull_rows(pool, wanted):
    """(tags, values) per pull of `pool`, newest first, of the rarities
    `wanted` (None for every one)."""
    # A Card Skin is named by the combatant it is for, and its pack's
    # rate-up is the combatant its Super Rare is for.
    skins = pool.pool == gh.SKIN_POOL
    out = []
    for pull in reversed(pool.pulls):
        if wanted is not None and pull.stars not in wanted:
            continue
        unit = gh.skin_wearer(pull.res_id) if skins else pull.res_id
        out.append(((star_tag(pull.stars),), (
            pull.number, gh.unit_name(unit), _stars(pull.stars), pull.pity,
            gh.unit_name(pull.featured) if pull.featured else "",
            pull.outcome or "", _when(pull.at))))
    return out


def imported_words(read, name, new, skipped):
    """What an import says it did."""
    text = "Read %s pulls from %s. %s of them were new to the history." \
        % (format(read, ","), name, format(max(0, new), ","))
    if skipped:
        text += "\n\n%s could not be placed in time and were left out." \
            % format(skipped, ",")
    return text


def exported_words(count, path):
    return "Exported %s pulls to %s." % (format(count, ","), path)


def export_name():
    return "gacha_history_%s.json" % datetime.now().strftime("%Y%m%d")
