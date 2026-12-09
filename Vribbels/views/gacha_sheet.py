"""The Overall Gacha Stats sheet laid out in pixels, without a toolkit.

`views.gacha_history.overall_rows` says what the sheet holds; this says
where each of its words starts. The fonts come in as `measure`
callables, text to pixels, and the distances as a `Gaps`, so the same
arithmetic serves any toolkit that can measure a string.

**The columns are stops measured from what the sheet holds**, each only
from the rows with something AFTER it: a luck row's long value has
nothing beside it, so it does not push the units column out. Every
column is also at least as wide as the reserved record's field in it
(`reserve`), so the columns stay put as the records change.

A `Beside` line sets several sections side by side, each part past the
furthest end of the part before it on any line of its run. A `Paired`
line has a second column, which starts `right_width` short of the room,
or past the first column's reserved record where that is further. The
first column's ties are cut to end short of the second (`fit_ties`);
the second column's are never cut, and run past the room, where the
widget clips them.
"""

from dataclasses import dataclass

import gacha_history as gh
from views.gacha_history import (
    SKINS_NOTE,
    SKINS_ONLY,
    STREAK,
    Beside,
    Noted,
    Paired,
    _heading,
    _left,
)

# The room every section's columns keep (`reserve`): a record's widest
# value, then this many ties, each a date and units as wide as one of
# the longest combatant names, the longest first.
WIDEST_COUNT = "99 pulls"
WIDEST_DATE = "0000-00-00"
SET_NAMES = 3

# What a field is drawn as: a heading's words, a heading's note, or a
# row's.
BOLD, NOTE, PLAIN = "bold", "note", "plain"
# A line's pitch: the first crosses nothing, a heading opens a section,
# every other line is a row.
TOP, HEADING, ROW = "top", "heading", "row"


@dataclass(frozen=True)
class Gaps:
    """The sheet's distances, in the measuring toolkit's pixels.

    `figure_to_value` from a row's name to its value; `value_to_units`
    from the value to its first tie; `units_to_date` within a tie;
    `tie_to_tie` from a date to the next tie's units; `beside` from one
    section to the next on the same lines; `note` from a heading to its
    note."""

    figure_to_value: int
    value_to_units: int
    units_to_date: int
    tie_to_tie: int
    beside: int
    note: int


@dataclass(frozen=True)
class Fonts:
    """`plain(text)` and `bold(text)`: a string's width in the sheet's
    row font and its heading font."""

    plain: object
    bold: object


@dataclass
class Layout:
    """The sheet's stops; the widest line; each line's own stops where
    it has them; each line's end; each line's first column's end. All
    in pixels from the line's start."""

    stops: list
    widest: int
    beside: dict
    ends: list
    left_ends: list


def combatant_names():
    """Every combatant's name the tables know."""
    from game_data import CHARACTERS
    return sorted({unit["name"] for unit in CHARACTERS.values()
                   if isinstance(unit, dict) and unit.get("name")})


def reserve(measure, names):
    """The record every section's columns make room for: the streak's
    figure, the widest value, then a tie for each of the `SET_NAMES`
    longest of `names`, longest first, each with a date."""
    longest = sorted(names, key=measure, reverse=True)[:SET_NAMES]
    longest += ["#99999"] * (SET_NAMES - len(longest))
    ties = ()
    for name in longest:
        ties += (name, WIDEST_DATE)
    return (STREAK % gh.STREAK_PULLS, WIDEST_COUNT) + ties


def column_stops(cells, measure, gaps, origin=0):
    """The stops of rows of fields set from `origin`: each column as
    wide as its widest text among the rows with something after it,
    then its gap."""
    stops, start = [], origin
    for column in range(max([len(row) for row in cells] + [1]) - 1):
        if column == 0:
            gap = gaps.figure_to_value
        elif column == 1:
            gap = gaps.value_to_units
        else:
            # A pair's units against its date; a date against the next
            # pair.
            gap = gaps.units_to_date if column % 2 == 0 else gaps.tie_to_tie
        widest = max(measure(row[column]) for row in cells
                     if len(row) > column + 1)
        start += widest + gap
        stops.append(start)
    return stops


def right_width(fonts, gaps, reserved):
    """The second column's width: the reserved record at the sheet's
    gaps, or the Card Skin Packs' heading and note where that is
    wider."""
    record = (column_stops([reserved], fonts.plain, gaps)[-1]
              + fonts.plain(reserved[-1]))
    noted = fonts.bold(SKINS_ONLY) + gaps.note + fonts.plain(SKINS_NOTE)
    return max(record, noted)


def beside_runs(rows):
    """The line numbers of each run of consecutive `Beside` lines."""
    runs = []
    for n, row in enumerate(rows):
        if not isinstance(row, Beside):
            continue
        if runs and runs[-1][-1] == n - 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    return runs


def layout(rows, fonts, gaps, room=None, right=None, reserved=None):
    """Where every line's fields start: see the module's docstring."""
    sides = [_left(row) for row in rows]
    lefts = [row.parts[0] if isinstance(row, Beside) else row
             for row in sides]
    extra = [reserved] if reserved else []
    stops = column_stops([row for row in lefts if not _heading(row)]
                         + extra, fonts.plain, gaps)

    def note_at(part, start):
        return start + fonts.bold(part.heading) + gaps.note

    def finish(part, start, local):
        if isinstance(part, Noted):
            return note_at(part, start) + fonts.plain(part.note)
        if isinstance(part, str):
            return start + fonts.bold(part)
        return ((local[len(part) - 2] if len(part) > 1 else start)
                + fonts.plain(part[-1]))

    def placed(own, part, start, local):
        if isinstance(part, Noted):
            own += [start, note_at(part, start)]
        elif isinstance(part, str):
            own.append(start)
        else:
            own += [start] + local[:len(part) - 1]

    ends = [finish(part, 0, stops) for part in lefts]
    beside = {}
    for run in beside_runs(sides):
        own = {n: [] if _heading(sides[n].parts[0])
               else stops[:len(sides[n].parts[0]) - 1] for n in run}
        for k in range(1, max(len(sides[n].parts) for n in run)):
            lines = [n for n in run if len(sides[n].parts) > k]
            start = max(ends[n] for n in lines) + gaps.beside
            local = column_stops([sides[n].parts[k] for n in lines
                                  if not _heading(sides[n].parts[k])],
                                 fonts.plain, gaps, start)
            for n in lines:
                part = sides[n].parts[k]
                placed(own[n], part, start, local)
                ends[n] = finish(part, start, local)
        for n in run:
            beside[n] = tuple(own[n])
    left_ends = list(ends)
    paired = [n for n, row in enumerate(rows) if isinstance(row, Paired)]
    if paired:
        # The first column's lines, and its reserved record, which keeps
        # the column clear of the second however short its records'
        # units are.
        furthest = [ends[n] for n in paired]
        if reserved:
            furthest.append(finish(reserved, 0, stops))
        start = max(furthest) + gaps.beside
        if room and right:
            start = max(start, room - right)
        local = column_stops([rows[n].right for n in paired
                              if not _heading(rows[n].right)] + extra,
                             fonts.plain, gaps, start)
        for n in paired:
            own = list(beside[n]) if n in beside else (
                [] if _heading(lefts[n]) else stops[:len(lefts[n]) - 1])
            placed(own, rows[n].right, start, local)
            beside[n] = tuple(own)
            ends[n] = finish(rows[n].right, start, local)
    return Layout(stops, max(ends + [1]), beside, ends, left_ends)


def second_column(rows, lay):
    """Where the second column starts, or None without one."""
    for n, row in enumerate(rows):
        if isinstance(row, Paired):
            first = len(fields(row)) - len(_part_fields(row.right))
            return ([0] + list(lay.beside[n]))[first]
    return None


def fit_ties(rows, fonts, gaps, available, right, reserved):
    """`rows` with the first column's ties cut to as many pairs as end
    short of the second column, keeping the OLDEST, on every line. The
    first column keeps the reserved record's ties at least. Without a
    second column, the cut is to `available`. Every record keeps its
    first pair, which is the record itself."""

    def parts(row):
        left = _left(row)
        return left.parts if isinstance(left, Beside) else (left,)

    def cut(part, pairs):
        return part if _heading(part) else part[:2 + 2 * pairs]

    def rebuilt(row, full):
        if isinstance(row, Paired):
            return Paired(rebuilt(row.left, full), row.right)
        if isinstance(row, Beside):
            return Beside(*(cut(part, full) for part in row.parts))
        return cut(row, full)

    full = max([(len(part) - 2) // 2 for row in rows
                for part in parts(row) if not _heading(part)] + [1])
    paired = any(isinstance(row, Paired) for row in rows)
    while True:
        out = [rebuilt(row, full) for row in rows]
        lay = layout(out, fonts, gaps, available, right, reserved)
        limit = available
        if paired:
            held = lay.stops[len(reserved) - 2] + fonts.plain(reserved[-1])
            limit = max(held, available - right - gaps.beside)
        if full > 1 and max(lay.left_ends + [0]) > limit:
            full -= 1
        else:
            return out


def _part_fields(part):
    if isinstance(part, Noted):
        return [(part.heading, BOLD), (part.note, NOTE)]
    if isinstance(part, str):
        return [(part, BOLD)]
    return [(field, PLAIN) for field in part]


def fields(row):
    """A line's fields in order, each (text, BOLD/NOTE/PLAIN)."""
    left = _left(row)
    parts = left.parts if isinstance(left, Beside) else (left,)
    if isinstance(row, Paired):
        parts += (row.right,)
    out = []
    for part in parts:
        out += _part_fields(part)
    return out


def pitch(n, row):
    """Line `n`'s pitch: `TOP`, `HEADING` or `ROW`, by its first
    column's first part."""
    left = _left(row)
    first = left.parts[0] if isinstance(left, Beside) else left
    return TOP if n == 0 else HEADING if _heading(first) else ROW


def placed_lines(rows, lay):
    """Each line as [(x, text, kind)]: its fields at the line's own
    stops where it has them, else the sheet's. A line with more fields
    than stops raises: its last fields would have nowhere to go."""
    out = []
    for n, row in enumerate(rows):
        starts = [0] + list(lay.beside.get(n, lay.stops))
        line = fields(row)
        if len(line) > len(starts):
            raise ValueError("sheet line %d has %d fields and %d stops"
                             % (n, len(line), len(starts)))
        out.append([(starts[i], text, kind)
                    for i, (text, kind) in enumerate(line)])
    return out
