"""What a patch changed in the game client's tables and English text.

    python docs/client_diff.py                      the two newest builds
    python docs/client_diff.py OLD NEW              two archived builds
    python docs/client_diff.py ... --tables REGEX   only these tables
    python docs/client_diff.py ... --text REGEX     changed text, by id or words
    python docs/client_diff.py ... --rows N         rows shown per table and kind
    python docs/client_diff.py ... --summary        a line per table

Reads `Vribbels/client_archive/` alone (`python docs/client_tables.py
--archive` keeps the installed build there), so both sides are read the
same way and the client is not opened.

A table prints as its new, gone and changed rows, each by its first
column. A changed row prints only the cells that differ, `column: old ->
new`; a new one its cells that hold something. A cell that is a text id
is followed by its English, from the build the cell is of. **A column
only one build has is named once, above the rows, and left out of
them**: the client moves a whole column to another table in some
patches, and every row would say so.

A row whose first column repeats in its table is told from its
namesakes by its place among them.

Where to look after a patch, and what each table feeds, is
`docs/client_data.md`.
"""

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "Vribbels"))

import client_archive                                       # noqa: E402

# A cell with nothing to say in a new row.
EMPTY = ("", None, "none", "NONE", 0, "0")
SHOWN = 160


def keyed(columns, rows):
    """{key: row}: the key a row's first column, with its place among
    the rows sharing it."""
    held, seen = {}, {}
    for row in rows:
        first = str(row.get(columns[0])) if columns else ""
        seen[first] = seen.get(first, 0) + 1
        held[first if seen[first] == 1 else f"{first} #{seen[first]}"] = row
    return held


def table_diff(old, new):
    """(columns gone, columns new, {key: row} new, {key: row} gone,
    {key: {column: (old, new)}} changed) between two `(columns, rows)`,
    either None for a table that build lacks."""
    old_columns, old_rows = old or ([], [])
    new_columns, new_rows = new or ([], [])
    before = keyed(old_columns, old_rows)
    after = keyed(new_columns, new_rows)
    shared = [c for c in new_columns if c in set(old_columns)]
    changed = {}
    for key, row in after.items():
        if key in before:
            cells = {c: (before[key].get(c), row.get(c)) for c in shared
                     if before[key].get(c) != row.get(c)}
            if cells:
                changed[key] = cells
    return ([c for c in old_columns if c not in set(new_columns)],
            [c for c in new_columns if c not in set(old_columns)],
            {k: r for k, r in after.items() if k not in before},
            {k: r for k, r in before.items() if k not in after}, changed)


def said(value, texts):
    """A cell as it prints, a text id's English after it."""
    words = texts.get(value) if isinstance(value, str) else None
    out = str(value) if words is None else f"{value} {words!r}"
    out = out.replace("\n", "\\n")
    return out if len(out) <= SHOWN else out[:SHOWN] + "..."


def print_table(name, parts, old_texts, new_texts, limit):
    gone_columns, new_columns, new, gone, changed = parts
    print(f"\n== {name}: {len(new)} new, {len(gone)} gone, "
          f"{len(changed)} changed")
    for word, columns in (("gone", gone_columns), ("new", new_columns)):
        if columns:
            print(f"   columns {word}: {', '.join(map(str, columns))}")
    for word, rows, texts in (("+", new, new_texts), ("-", gone, old_texts)):
        for key, row in list(rows.items())[:limit]:
            cells = "; ".join(f"{c}={said(v, texts)}" for c, v in row.items()
                              if v not in EMPTY and str(v) != key)
            print(f" {word} {key}: {cells}")
        if len(rows) > limit:
            print(f" {word} ... {len(rows) - limit} more")
    for key, cells in list(changed.items())[:limit]:
        print(f" ~ {key}: " + "; ".join(
            f"{c}: {said(a, old_texts)} -> {said(b, new_texts)}"
            for c, (a, b) in cells.items()))
    if len(changed) > limit:
        print(f" ~ ... {len(changed) - limit} more")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="client_diff.py")
    parser.add_argument("old", nargs="?", type=int)
    parser.add_argument("new", nargs="?", type=int)
    parser.add_argument("--tables")
    parser.add_argument("--text")
    parser.add_argument("--rows", type=int, default=40)
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args(argv)
    folder = client_archive.folder_of(REPO / "Vribbels")
    held = client_archive.builds(folder)
    if args.old is None and len(held) < 2:
        print("the archive holds fewer than two builds")
        return 1
    old_build = held[-2] if args.old is None else args.old
    new_build = held[-1] if args.new is None else args.new
    old = client_archive.open_build(folder, old_build)
    new = client_archive.open_build(folder, new_build)
    print(f"build {old_build} -> {new_build}")
    old_texts, new_texts = old.text(), new.text()

    if args.text:
        wanted = re.compile(args.text, re.IGNORECASE)
        for key in sorted(set(old_texts) | set(new_texts)):
            a, b = old_texts.get(key), new_texts.get(key)
            if a != b and any(wanted.search(t) for t in (key, a or "",
                                                         b or "")):
                print(f"{key}\n   - {a!r}\n   + {b!r}")
        return 0

    pattern = re.compile(args.tables or "", re.IGNORECASE)
    names = [{f[3:-3] for f in side.archive.files if f.startswith("db/")}
             for side in (old, new)]
    for name in sorted(names[0] | names[1]):
        if not pattern.search(name):
            continue
        a = old.table(name) if name in names[0] else None
        b = new.table(name) if name in names[1] else None
        if a == b:
            continue
        parts = table_diff(a, b)
        if not any(parts):
            continue
        if args.summary:
            gone_columns, new_columns, added, gone, changed = parts
            mark = "NEW TABLE " if a is None else \
                "GONE TABLE " if b is None else ""
            columns = "".join(
                f"  {word}cols {','.join(map(str, held_columns))}"
                for word, held_columns in (("-", gone_columns),
                                           ("+", new_columns))
                if held_columns and not mark)
            print(f"{mark}{name}: +{len(added)} -{len(gone)} "
                  f"~{len(changed)}{columns}")
        else:
            print_table(name, parts, old_texts, new_texts, args.rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
