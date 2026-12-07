"""The spacing registry has to survive being imported.

Every entry is built by `register_all()` at import time, and nothing
else in this project imports that module -- the audit does, and the
audit only runs when the maintainer launches the GUI with a flag and
the window in front of them. So a registry that raises, or registers a
malformed entry, stays broken until someone sets up a screenshot run.

That is exactly the shape of failure `checks/` exists for: quiet, and
discovered at the worst moment.

What it enforces beyond "it imports":

  * every gap states its AXIS, so the table can be read one direction
    at a time. `track` rejects anything but "h"/"v"; this is what makes
    sure the rejection is reached without a GUI.
  * every NAME is unique. Names are the baseline's keys, so a duplicate
    silently drops one entry's reading and reports the other twice.
  * every RULE is one the docs table spells, the same constraint the
    marker check applies to the widget code -- OR, for a gap flagged
    `target unique`, a string some `# spacing: unique -- <what>` in the
    widget code spells and the doc's uniques table prices. A unique
    names no rule, so without that pair it could not be tracked at all;
    with it, it is checked against two copies exactly as a rule is.
  * a gap flagged `target rule` really is the number the rule
    derives, and one flagged `exception`/`inferred` really is not. The
    flag decides whether a later reader may "correct" the number from
    the rule, so a target that lies about where it came from is worse
    than a wrong number -- it is a wrong number nobody is allowed to
    question. **State the flag per entry.** Deriving it from membership
    of a table marks every entry in that table alike, and a panel
    answering a DIFFERENT rule at that rule's own number is then filed
    as a hand reading nobody may touch.
  * a gap whose target is a floor (`MINIMUM_GAPS`) has a marker ending
    opening `minimum -- ` under its rule, and the reverse -- see
    `_minimums`.
  * importing twice does not double the registry, which a second
    `register_all` call otherwise does.
"""

import glob
import importlib
import re
from pathlib import Path

from ._harness import REPO_ROOT, SOURCE_ROOT, add_source_to_path

NAME = "spacing registry"

VALID_AXES = ("h", "v")
VALID_SOURCES = ("rule", "exception", "inferred", "unique")

UNIQUES_HEADING = "## The uniques, as a table"

# What a uniques row puts in its Distance column to say "no entry may
# measure this". An em dash, so a hyphen typed by hand does not pass for
# it -- the whole point of the mark is that leaving a number out has to
# be a deliberate act.
UNTRACKED_MARK = "—"


def _rule_targets():
    """{marker: target} for every rule the docs table gives ONE number.

    Read from the table rather than restated here, for the same reason
    the marker check reads the marker column from it: a second copy of a
    number does not fail when it drifts, it just disagrees quietly.

    A trailing qualifier is fine: "5px, all edges" still names one
    number. What is left out is a target with an ALTERNATIVE -- "2px
    (5px where the title has no descender)", "16px, or min 16px where
    the distance varies" -- because there the condition is what decides
    and the registry derives it per entry.
    """
    doc = (REPO_ROOT / "docs" / "ui_spacing.md").read_text(
        encoding="utf-8")
    targets = {}
    for row in doc.splitlines():
        cells = [c.strip() for c in row.split("|")]
        if len(cells) < 5:
            continue
        marker = re.fullmatch(r"`([^`]+)`", cells[3])
        plain = re.fullmatch(r"(\d+)px(?:,(?! or ).*)?", cells[2])
        if marker and plain:
            targets[marker.group(1)] = int(plain.group(1))
    return targets


def _unique_rows():
    """The doc's uniques table, as ({what: target}, {what not tracked}).

    A `unique` names no rule, so the registry carries the marker's own
    `<what>` in its rule field. This table is the second copy that makes
    that field checkable -- without it any string at all would pass, and
    the guard that catches a drifted rule name would have a hole in it
    exactly the shape of a typo.

    A row's Distance is either a plain `<n>px`, which says an entry must
    measure it, or the em dash, which says none may. There is no third
    reading: a unique that ought to be tracked and quietly never was
    would otherwise look exactly like one that cannot be, which is the
    hole this table exists to close.
    """
    doc = (REPO_ROOT / "docs" / "ui_spacing.md").read_text(
        encoding="utf-8")
    section = doc.split(UNIQUES_HEADING, 1)
    if len(section) < 2:
        return None, None, None
    targets, untracked, malformed = {}, set(), {}
    for row in section[1].split("\n## ")[0].splitlines():
        cells = [c.strip() for c in row.split("|")]
        if len(cells) < 6:
            continue
        what = re.fullmatch(r"`([^`]+)`", cells[1])
        if not what:
            continue
        plain = re.fullmatch(r"(\d+)px", cells[3])
        if plain:
            targets[what.group(1)] = int(plain.group(1))
        elif cells[3] == UNTRACKED_MARK:
            untracked.add(what.group(1))
        else:
            malformed[what.group(1)] = cells[3]
    return targets, untracked, malformed


def _unique_whats():
    """Every `<what>` a `unique` marker in the widget code spells."""
    whats = set()
    for path in glob.glob(str(SOURCE_ROOT / "**" / "*.py"), recursive=True):
        if "__pycache__" in path or "_capture_addon" in path:
            continue
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"#\s*spacing:\s*unique -- (.+?)\s*$",
                             text, re.MULTILINE):
            whats.add(m.group(1).rsplit(" -- ", 1)[0])
    return whats


def _excepted_rules():
    """Rules the widget code says some site deliberately breaks.

    Only the `exception` form counts. A `unique` site has no rule at
    all, so it never produces a registry entry naming one -- accepting
    it here would let any unique marker anywhere excuse every miss.
    """
    excepted = set()
    for path in glob.glob(str(SOURCE_ROOT / "**" / "*.py"), recursive=True):
        if "__pycache__" in path or "_capture_addon" in path:
            continue
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"#\s*spacing:\s*exception -- (.+?)\s*$",
                             text, re.MULTILINE):
            excepted.add(m.group(1).rsplit(" -- ", 1)[0])
    return excepted


def _minimum_rules():
    """The rule of every marker in the widget code that opens
    `minimum -- `."""
    from .check_spacing_markers import MARKER, minimum_of
    found = set()
    for path in glob.glob(str(SOURCE_ROOT / "**" / "*.py"), recursive=True):
        if "__pycache__" in path or "_capture_addon" in path:
            continue
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        for m in MARKER.finditer(text):
            body, floor = minimum_of(m.group(1))
            if floor:
                found.add(body.partition(" -- ")[0])
    return found


def _minimums(sa, registry):
    """A floor is stated twice -- `MINIMUM_GAPS` and the site's marker
    -- and nothing ties an entry to its call site, so the two are paired
    by rule, as the exception check pairs a miss with its marker."""
    failures = []
    names = {g.name for g in sa.REGISTRY}
    for name in sorted(getattr(registry, "MINIMUM_GAPS", ())):
        if name not in names:
            failures.append(
                f"MINIMUM_GAPS names {name!r}, which nothing registers: a "
                f"renamed entry has lost its floor and reads as exact")
    marked = _minimum_rules()
    floors = {g.rule for g in sa.REGISTRY if g.minimum}
    for rule in sorted(floors - marked):
        failures.append(
            f"an entry under {rule!r} is a minimum, and no marker for "
            f"that rule opens `minimum -- `. The site has to say its "
            f"distance is a floor, or the next reader tunes it to a value")
    for rule in sorted(marked - floors):
        failures.append(
            f"a marker for {rule!r} opens `minimum -- ` and no entry under "
            f"that rule is in MINIMUM_GAPS, so the audit holds the gap to "
            f"an exact value the site says it does not have")
    return failures


def _minimum_judged(sa):
    """The table and the baseline read a floor as a floor.

    Fed rows built here, the way `_measure_tabs` builds them: the audit
    itself only runs on a live window, so its judging is otherwise
    never exercised headlessly."""
    import json
    import os
    import tempfile
    rows = [(name, 8, value, "", "Optimizer", "h", False, False, "rule",
             floor)
            for name, value, floor in (("above floor", 9, True),
                                       ("below floor", 7, True),
                                       ("exact off", 9, False))]
    lines = []
    sa._print_table(rows, lines.append)
    flagged = {name for name, *_ in rows
               if any(name in line and "<-" in line
                      for line in lines)}
    failures = []
    if flagged != {"below floor", "exact off"}:
        failures.append(
            f"the audit flags {sorted(flagged)} of a floor read at 9, a "
            f"floor read at 7 and an exact 8 read at 9 -- not the last "
            f"two. A floor passes at its target or above.")
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({name: 8 for name, *_ in rows}, fh)
        said = []
        sa.compare_baseline(rows, path=path, out=said.append)
    finally:
        os.remove(path)
    changed = {name for name, *_ in rows
               if any(name in line and "CHANGED" in line for line in said)}
    if changed != {"below floor", "exact off"}:
        failures.append(
            f"the baseline reports {sorted(changed)} as changed -- a "
            f"floor's reading moving above it is not a change.")
    return failures


def run():
    add_source_to_path()
    failures = []

    from ui import spacing_audit as sa
    registry = importlib.import_module("ui.spacing_registry")

    if not sa.REGISTRY:
        return ["the registry is empty -- register_all() did not run on "
                "import, so the audit would measure nothing and report a "
                "clean table"]

    rules = {v for k, v in vars(registry).items()
             if k.startswith("RULE_") and isinstance(v, str)}
    rule_targets = _rule_targets()
    excepted = _excepted_rules()
    unique_targets, untracked, malformed = _unique_rows()
    unique_whats = _unique_whats()
    if unique_targets is None:
        failures.append(
            f"docs/ui_spacing.md no longer contains {UNIQUES_HEADING!r}. "
            f"That table is the second copy of every unique's number; "
            f"without it the rule field accepts any string at all. Update "
            f"UNIQUES_HEADING in checks/check_spacing_registry.py to match "
            f"the doc.")
        unique_targets, untracked, malformed = {}, set(), {}

    measured = {g.rule for g in sa.REGISTRY if g.target_source == "unique"}
    for what in sorted(unique_whats):
        if what not in unique_targets and what not in untracked:
            failures.append(
                f"the unique {what!r} is marked in the widget code but has "
                f"no row in the doc's uniques table. Give it a distance and "
                f"an entry, or the {UNTRACKED_MARK} and a reason -- an "
                f"unmarked one is indistinguishable from one nobody got "
                f"round to tracking")
    for what, cell in sorted(malformed.items()):
        failures.append(
            f"the uniques table gives {what!r} a Distance of {cell!r}, "
            f"which is neither `<n>px` nor {UNTRACKED_MARK}. Prose there "
            f"reads as a reason and is treated as neither tracked nor "
            f"deliberately untracked")
    for what in sorted(set(unique_targets) | untracked):
        if what not in unique_whats:
            failures.append(
                f"the uniques table has a row for {what!r}, which no "
                f"marker in the widget code spells. Either the marker was "
                f"reworded or the site is gone")
    for what, target in sorted(unique_targets.items()):
        if what not in measured:
            failures.append(
                f"the uniques table prices {what!r} at {target}px and "
                f"nothing measures it. A number no entry reads is a claim "
                f"about the screen that never gets tested")
    for what in sorted(untracked):
        if what in measured:
            failures.append(
                f"{what!r} carries {UNTRACKED_MARK} in the uniques table, "
                f"which says no entry may measure it, and one does. Give "
                f"the row its distance instead")

    seen = {}
    for g in sa.REGISTRY:
        if g.axis not in VALID_AXES:
            failures.append(f"{g.name!r} has axis {g.axis!r}, not h or v")
        if g.target_source not in VALID_SOURCES:
            failures.append(
                f"{g.name!r} has target_source {g.target_source!r}; "
                f"expected one of {VALID_SOURCES}")
        if not isinstance(g.target, int):
            failures.append(
                f"{g.name!r} has a non-integer target {g.target!r}")
        # A rule field outside the rules table is allowed for ONE thing:
        # a `unique`, which by definition has no rule to name. It has to
        # be spelled by a marker in the widget code AND priced by the
        # doc's uniques table, so it is checked against two copies just
        # as a rule name is -- see `_unique_targets`.
        if g.rule not in rules:
            if g.target_source != "unique":
                failures.append(
                    f"{g.name!r} names rule {g.rule!r}, which has no RULE_ "
                    f"constant -- the marker check compares those against "
                    f"the docs table, so a rule invented here escapes it. "
                    f"A gap no rule covers is flagged `target unique`")
            elif g.rule not in unique_whats:
                failures.append(
                    f"{g.name!r} is flagged `target unique` and names "
                    f"{g.rule!r}, which no `# spacing: unique -- ...` "
                    f"marker in the widget code spells. A unique with no "
                    f"site is a string nothing can be greppped back to")
            elif g.rule not in unique_targets:
                failures.append(
                    f"{g.name!r} names unique {g.rule!r}, which has no row "
                    f"with a plain `<n>px` distance in the doc's uniques "
                    f"table. That table is what makes this number "
                    f"checkable; without a row it is unreviewed")
            elif g.target != unique_targets[g.rule]:
                failures.append(
                    f"{g.name!r} carries {g.target} where the doc's uniques "
                    f"table gives {unique_targets[g.rule]} for {g.rule!r}. "
                    f"One of the two has drifted")
        elif g.target_source == "unique":
            failures.append(
                f"{g.name!r} is flagged `target unique` but names "
                f"{g.rule!r}, which IS a rule. A gap a rule covers is on "
                f"the rule or an `exception` to it, never a unique")
        # Every rule with one number in the docs table is compared
        # against THAT, including the title and tab-list rules.
        #
        # **Never compare a target against the function that produced
        # it.** A rule deriving its target per string would want that,
        # and the comparison could not then fail whatever either side
        # said -- a check that passes by construction. It is the table
        # this reads, and only the table.
        expected = rule_targets.get(g.rule)
        where = "the docs table gives for that rule"
        # A target that misses its rule means the site breaks the rule,
        # and a site that breaks a rule carries an `exception` or a
        # `unique` saying so. This finds the marker for the RULE, not for
        # this panel -- nothing ties an entry to a call site -- so it
        # catches a miss nobody marked anywhere, not a miss marked on the
        # wrong panel.
        if (expected is not None and g.target != expected
                and g.rule not in excepted):
            failures.append(
                f"{g.name!r} carries {g.target} where its rule asks "
                f"{expected}, but no `exception` or `unique` marker in "
                f"the widget code says that rule is broken. A miss with "
                f"nothing marking it reads as a target someone typed "
                f"wrong")
        if expected is not None:
            if g.target_source == "rule" and g.target != expected:
                failures.append(
                    f"{g.name!r} is flagged `target rule` but carries "
                    f"{g.target}, where {expected} is what {where}. Either "
                    f"the number is a hand reading and should say so, or it "
                    f"is wrong")
            if g.target_source != "rule" and g.target == expected:
                failures.append(
                    f"{g.name!r} is flagged `target {g.target_source}` but "
                    f"carries {expected}, exactly what {where}. A target "
                    f"claiming to be a reading cannot be corrected from the "
                    f"rule by a later reader -- do not spend that on a number "
                    f"the rule already gives")
        # A scenario nobody registered costs the gap its reading: the
        # audit prints `no scenario <name>` in the value column and
        # moves on, so the row is still there and still looks like a
        # row. `None` is the one that gets there by accident, from a
        # `.get` whose default was left off.
        if g.scenario != "default" and g.scenario not in sa.SCENARIOS:
            failures.append(
                f"{g.name!r} names scenario {g.scenario!r}, which nothing "
                f"registered. The gap goes unmeasured and reports the "
                f"missing scenario where its distance would be.")
        key = (g.name, g.scenario)
        if key in seen:
            failures.append(
                f"{g.name!r} is registered twice in scenario "
                f"{g.scenario!r}; names are the baseline's keys, so one "
                f"reading would be lost silently")
        seen[key] = g

    failures.extend(_minimums(sa, registry))
    failures.extend(_minimum_judged(sa))

    # register_all() appends, so calling it again doubles everything.
    # Re-importing must not: the module body runs once.
    before = len(sa.REGISTRY)
    importlib.import_module("ui.spacing_registry")
    if len(sa.REGISTRY) != before:
        failures.append(
            f"re-importing the registry grew it from {before} to "
            f"{len(sa.REGISTRY)} entries")
    failures.extend(_imports_resolve(registry))

    return failures


def _imports_resolve(registry):
    """Every `from x import name` in the registry, its functions'
    included, names something `x` still holds. A scenario imports what
    it opens only when the audit runs it, so a name moved elsewhere
    fails that scenario's every gap at the next audit and nowhere
    before."""
    import ast
    source = Path(registry.__file__).read_text(encoding="utf-8")
    failures = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ImportFrom):
            continue
        name = node.module or ""
        if node.level:
            package = registry.__package__.rsplit(".", node.level - 1)[0]
            name = package + ("." + name if name else "")
        try:
            module = importlib.import_module(name)
        except ImportError as exc:
            failures.append(f"the registry imports from {name} (line "
                            f"{node.lineno}), which does not import: {exc}")
            continue
        for alias in node.names:
            if alias.name == "*" or hasattr(module, alias.name):
                continue
            try:
                importlib.import_module(f"{name}.{alias.name}")
            except ImportError:
                failures.append(
                    f"the registry imports {alias.name} from {name} (line "
                    f"{node.lineno}), which holds no such name: the audit "
                    f"scenario using it fails every gap it measures")
    return failures


def _restore_kinds_moved():
    # The Setup tab and the registry imported first, as they hold the
    # name too: the fault is the name gone from where the registry's
    # scenario looks, not a module that no longer imports.
    add_source_to_path()
    importlib.import_module("ui.tabs.setup_tab")
    importlib.import_module("ui.spacing_registry")
    import views.setup
    del views.setup.RESTORE_KINDS


# What this check must catch, for `checks/faults.py`.
FAULTS = [
    ("a name the registry imports moved", _restore_kinds_moved, None, None,
     "which holds no such name"),
]
