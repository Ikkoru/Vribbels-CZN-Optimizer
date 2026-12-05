"""A block of source lines a tool writes, fenced by two marker comments.

`docs/chaos_runs.py --ship` writes the live season's measured Chaos
figures into `chaos_estimate.SHIPPED`, and `docs/client_tables.py
--ship` the live season's client-read payouts into
`views.checklist.SEASON_ESTIMATE`, each between

    # <tag> block start <key>
    ...
    # <tag> block end <key>

Everything outside the markers is the maintainer's and is never
touched: a hand comment above an entry, another season's entry, the
hand-counted terms beside the written ones.
"""

import re


def markers(tag, key):
    return f"# {tag} block start {key}", f"# {tag} block end {key}"


def replace(text, tag, key, body):
    """`text` with the lines between `tag`'s markers for `key` made
    `body` (lines without their newline, indented as they are to
    stand), or None where `text` holds no such markers. Raises
    ValueError for a start without its end, or either twice."""
    start, end = markers(tag, key)
    lines = text.split("\n")
    found = [i for i, line in enumerate(lines) if line.strip() == start]
    ended = [i for i, line in enumerate(lines) if line.strip() == end]
    if not found and not ended:
        return None
    if len(found) != 1 or len(ended) != 1 or ended[0] < found[0]:
        raise ValueError(f"`{start}` and `{end}` are not one pair")
    return "\n".join(lines[:found[0] + 1] + list(body) + lines[ended[0]:])


def insert(text, tag, key, body, before, indent):
    """`text` with `body` and its markers, at `indent`, put before the
    first line matching the regex `before`; None where none does."""
    start, end = markers(tag, key)
    lines = text.split("\n")
    at = next((i for i, line in enumerate(lines)
               if re.match(before, line)), None)
    if at is None:
        return None
    fenced = [indent + start] + list(body) + [indent + end]
    return "\n".join(lines[:at] + fenced + lines[at:])
