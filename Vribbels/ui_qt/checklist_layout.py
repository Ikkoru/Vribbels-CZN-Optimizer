"""Where everything on a Checklist row sits, in pixels: a column's stops,
its width, and each row's runs of text placed against them; the same
for the Expiring Items block.

No toolkit: every width comes from a `measure(text) -> int` callable, so
this is the arithmetic of the Tk tab's `_column_geometry` and its Text's
tab stops, with the Qt spacing levels where the Tk tab had its levers.
`ui_qt/checklist_tab.py` paints what this places.

**A row's words and its readings sit at TAB STOPS**, as they did in the
Tk Text: a reading starts at its block's stop however long the words
beside it are, so the readings of a column line up. The stops of one
row come from its line tags (`views.checklist._row_tags`); a row with no
stop tag takes the column's default. A tab takes the first stop past
the cursor; a right-aligned stop ends the text there.

**A column RESERVES room rather than fitting**: each row's `widest` is
the longest reading it can show, so a figure gaining a digit moves
nothing. A shop heading never votes on the column's stop -- its total
and countdown hang off its own words -- and a row showing no value has
no say either.
"""

from dataclasses import dataclass

from views.checklist import (
    COLUMN_RESERVE,
    COUNTDOWN_EVENTS,
    COUNTDOWN_FIXED,
    COUNTDOWN_STOP_PREFIX,
    HEAD_STATE_TAGS,
    MIDDLE_ROWS,
    MIDDLE_STOP_PREFIX,
    MIDDLE_STOP_TAG,
    MIDDLE_WIDEST,
    SEGMENT_GAP,
    SHOP_HEAD_PREFIX,
    SHOP_PRICE_APART,
    SHOP_STOP_PREFIX,
    SHOP_TOTAL_FALLBACK,
    SHOP_TOTAL_RESERVE,
    SPLIT_COLUMNS,
    VALUE_STOP_PREFIX,
    WIDEST_COUNTDOWN,
    _is_shop,
    _label_lines,
    _value_blocks,
    countdown_group,
    countdown_reserve,
    is_countdown,
)

LEFT, RIGHT = "left", "right"


@dataclass(frozen=True)
class Geometry:
    """One column's layout: its default stop, its width, and {line tag:
    ((x, LEFT or RIGHT), ...)} for the tags that carry stops of their
    own."""

    default: int
    width: int
    stops: dict

    def tabs(self, line_tags):
        """The stops a row with `line_tags` writes its readings to."""
        for tag in line_tags[1:]:
            if tag in self.stops:
                return self.stops[tag]
        return ((self.default, LEFT),)


def head_stop(measure, words, gap):
    """Where a shop heading's total starts: off the heading's OWN words,
    a label's gap after them. The total belongs to the shop it names,
    not to the column of readings."""
    return measure(words) + gap


def column_geometry(measure, title, rows, overhead, gap, finished_width,
                    reserve=None):
    """The `Geometry` of one column's rows.

    `overhead` is how far a checkbox row's words start from its edge,
    `gap` the distance from a row's words to its reading, and
    `finished_width` the `Finished?` box's whole width. `reserve` is the
    rows sized for but not drawn, `COLUMN_RESERVE`'s by default: a shut
    seasonal shop keeps the width of its last shelves.

    In a column of `SPLIT_COLUMNS` each block of `_value_blocks` takes
    its own stop off its own voters, and the column is as wide as the
    widest of them.
    """
    measured = list(rows) + list(COLUMN_RESERVE.get(title, ())
                                 if reserve is None else reserve)
    votes = [(key, label, w) for key, label, w in measured
             if w and not key.startswith(SHOP_HEAD_PREFIX)]
    blocks = _value_blocks(measured) if title in SPLIT_COLUMNS and votes \
        else {}
    groups = {}
    for key, label, w in votes or measured:
        groups.setdefault(blocks.get(key), []).append((label, w, key))
    # A row of `MIDDLE_ROWS` needs its label, a gap and the widest middle
    # segment before its block's values can start; a shop row priced
    # apart, its price (`SHOP_PRICE_APART`).
    middle = gap + measure(MIDDLE_WIDEST)
    priced = {key: SHOP_PRICE_APART[key] for key, _l, _w in measured
              if key in SHOP_PRICE_APART}
    beside = {key: gap + measure(words) for key, words in priced.items()}
    stops, widest = {}, {}
    for block, members in groups.items():
        stops[block] = gap + max(
            measure(_label_lines(key, label)[-1])
            + (overhead if _is_shop(key) else 0)
            + (middle if key in MIDDLE_ROWS else 0) + beside.get(key, 0)
            for label, _w, key in members)
        widest[block] = max([measure(w) for _l, w, _k in members if w]
                            or [0])
    first = next((blocks.get(key) for key, _l, _w in rows
                  if blocks.get(key) in stops), None)
    default = stops.get(COUNTDOWN_FIXED, stops.get(first, next(
        iter(stops.values()), gap)))
    tags = {VALUE_STOP_PREFIX + block: ((at, LEFT),)
            for block, at in stops.items()
            if block and str(block).startswith(SHOP_HEAD_PREFIX)}
    # The middle column: right-aligned at the edge that centres its
    # widest segment between the rows' labels and their values.
    centred = [(measure(label), stops.get(blocks.get(key), default))
               for key, label, _w in rows if key in MIDDLE_ROWS]
    if centred:
        words, base = max(centred)
        tags[MIDDLE_STOP_TAG] = (
            (round((words + base + measure(MIDDLE_WIDEST)) / 2), RIGHT),
            (base, LEFT))
    # A shop's rows priced apart, at a stop of the shop's own: its
    # widest price centred between those rows' checkboxes and the value
    # stop they share.
    heads = _value_blocks(rows)
    for head in sorted({heads[key] for key, _l, _w in rows if key in priced}):
        members = [(key, label) for key, label, _w in rows
                   if key in priced and heads[key] == head]
        words = max(measure(label) + overhead for _k, label in members)
        wide = max(measure(priced[key]) for key, _l in members)
        base = stops.get(blocks.get(members[0][0]), default)
        tags[MIDDLE_STOP_PREFIX + head] = (
            (round((words + base + wide) / 2), RIGHT), (base, LEFT))
    content = max([stops[block] + widest[block] for block in stops]
                  or [0])
    # **A shop heading's line is outside those columns**, hanging off its
    # own words: its total, then whatever else the heading shows. So the
    # column is as wide as whichever reaches further.
    reach = 0
    for key, label, w in measured:
        if not key.startswith(SHOP_HEAD_PREFIX):
            continue
        own = head_stop(measure, _label_lines(key, label)[-1], gap)
        total = measure(SHOP_TOTAL_RESERVE.get(key, SHOP_TOTAL_FALLBACK))
        reach = max(reach, own + total + (measure(w) if w else 0))
        # Two stops, both the heading's own: the total, and whatever
        # follows it. The second cannot be the column's stop: a total
        # is wider than the room between a heading and that stop.
        tags[SHOP_STOP_PREFIX + key] = ((own, LEFT), (own + total, LEFT))
    # **A stop per group of countdowns**, measured against that group's
    # own readings, so a long reading in one does not push the other's
    # deadlines across. The room before the deadlines is `SEGMENT_GAP`
    # in the rows' own face.
    for group in sorted({countdown_group(key) for key, _l, _w in rows}
                        - {None}):
        base = stops.get(group, default)
        widest_reading = max([measure(countdown_reserve(w))
                              for key, _l, w in rows
                              if countdown_group(key) == group] or [0])
        at = base + widest_reading + measure(SEGMENT_GAP)
        if group == COUNTDOWN_EVENTS:
            # And the Events group has one more, for the `Finished?` box
            # at the end of a row whose ceiling nothing proves. Reserved
            # whether or not any row asks today: a column that widened
            # the moment a question opened would move every row in it.
            box = at + measure(WIDEST_COUNTDOWN) + measure(SEGMENT_GAP)
            tags[COUNTDOWN_STOP_PREFIX + group] = (
                (base, LEFT), (at, LEFT), (box, LEFT))
            reach = max(reach, box + finished_width)
        else:
            tags[COUNTDOWN_STOP_PREFIX + group] = ((base, LEFT), (at, LEFT))
            reach = max(reach, at + measure(WIDEST_COUNTDOWN))
    return Geometry(default, max(content, reach), tags)


# ------------------------------------------------------------ one row

@dataclass(frozen=True)
class Run:
    """One stretch of a row as drawn.

    `kind` is "label" (the row's words, one run per line), "box" (a
    product's checkbox, at the row's start), "total" (a shop heading's
    own total), "value" (a reading), or "finished" (the `Finished?`
    box). `state` is what colours it (`views.checklist_record.ink`), or
    None for the ordinary foreground. `line` counts from the row's first
    line; `x` and `width` are pixels from the row's left edge.
    """

    kind: str
    text: str
    x: int
    width: int
    line: int = 0
    state: object = None


def next_stop(x, width, tabs):
    """Where text `width` wide starts after a tab at `x`: at the first
    stop past `x`, ended there where it is right-aligned. Past the last
    stop the last two's spacing repeats, as a Tk Text extrapolates."""
    stops = list(tabs)
    if stops and stops[-1][0] <= x:
        step = (stops[-1][0] - stops[-2][0]) if len(stops) > 1 \
            else stops[-1][0]
        step = max(step, 1)
        at = stops[-1][0]
        while at <= x:
            at += step
        stops.append((at, stops[-1][1]))
    for at, align in stops:
        if at > x:
            return max(x, at - width) if align == RIGHT else at
    return x


def place(drawn, geometry, measure, overhead, finished_width):
    """A row's runs: its words (or checkbox and words), then its total
    and readings at the stops its line tags give, then its `Finished?`
    box. `drawn` is one form of `views.checklist_record.draw`.

    The readings go on the words' LAST line: a shop heading's second
    line carries its total and countdown. A countdown in a group goes to
    the group's stop, through two tabs where the row has no reading, so
    a row that is only a deadline lines up with the deadlines beside it.
    """
    (key, label, _ticked, segments, finished), line_tags, label_tags, total \
        = drawn
    lines = _label_lines(key, label)
    runs = []
    x = 0
    if _is_shop(key):
        runs.append(Run("box", "", 0, overhead))
        x = overhead
    last = len(lines) - 1
    label_state = label_tags[0] if label_tags else None
    for index, words in enumerate(lines):
        width = measure(words)
        runs.append(Run("label", words, x, width, index, label_state))
        if index == last:
            x += width
    tabs = geometry.tabs(line_tags)

    def tab_to(text, kind, state, count=1):
        nonlocal x
        width = measure(text)
        for step in range(count):
            x = next_stop(x, width if step == count - 1 else 0, tabs)
        runs.append(Run(kind, text, x, width, last, state))
        x += width

    if total:
        words, state = total
        tab_to(words, "total", HEAD_STATE_TAGS.get(state, state))
    aligned = any(str(tag).startswith(COUNTDOWN_STOP_PREFIX)
                  for tag in line_tags)
    middle = any(tag == MIDDLE_STOP_TAG
                 or str(tag).startswith(MIDDLE_STOP_PREFIX)
                 for tag in line_tags)
    for index, (words, state) in enumerate(segments):
        words = str(words)
        if middle:
            tab_to(words, "value", state)
        elif aligned and is_countdown(words):
            tab_to(words, "value", state, 2 if not index else 1)
        elif not index:
            tab_to(words, "value", state)
        else:
            x += measure(SEGMENT_GAP)
            width = measure(words)
            runs.append(Run("value", words, x, width, last, state))
            x += width
    if finished is not None:
        x = next_stop(x, 0, tabs)
        runs.append(Run("finished", "", x, finished_width, last,
                        bool(finished[2])))
    return tuple(runs)


# ------------------------------------------------------------ Expiring

@dataclass(frozen=True)
class ExpiringLayout:
    """Expiring Items laid out: `per_column` lines to a column, each
    column's field x positions (`fields[column][field]`), and the whole
    block's width."""

    per_column: int
    fields: tuple
    width: int

    def cell(self, index):
        """(column, line) of row `index`."""
        return divmod(index, self.per_column)


def expiring_layout(measure, rows, per_column, label_gap, column_gap):
    """`rows` as `views.checklist.expiring_rows` gives them, `per_column`
    to a column, top to bottom and then on into the next.

    **Each column's stops are its own**: its widest name and the label
    gap, its widest count and the gap a reading keeps from its countdown
    (`SEGMENT_GAP`), its widest countdown; the next column's names start
    `column_gap` after that. FITTED rather than reserved, so the columns
    sit left-aligned at that gap.
    """
    per_column = max(1, per_column)
    columns = [rows[at:at + per_column]
               for at in range(0, len(rows), per_column)]
    fields_out = []
    start = end = 0
    for at, column in enumerate(columns):
        if at:
            start = end + column_gap
        count = max(len(segments) for _key, segments in column)
        widest = [max([measure(str(segments[field][0]))
                       for _key, segments in column
                       if field < len(segments)] or [0])
                  for field in range(count)]
        edge, xs = start, []
        for field, wide in enumerate(widest):
            if field == 1:
                edge += label_gap
            elif field:
                edge += measure(SEGMENT_GAP)
            xs.append(edge)
            edge += wide
        fields_out.append(tuple(xs))
        end = edge
    return ExpiringLayout(per_column, tuple(fields_out), end)
