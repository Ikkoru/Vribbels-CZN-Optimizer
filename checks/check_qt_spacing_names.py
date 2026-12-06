"""Every distance in the Qt shell is a named spacing level.

`ui_qt/spacing.py` holds the levels and the helpers that lay them out;
a number written straight into `setSpacing`, `setContentsMargins`,
`addSpacing` or a `QSpacerItem` anywhere else is a distance no level
names. The audit cannot catch it -- it holds the geometry to what the
layout says, and a layout set by hand says nothing it can compare --
and the next change to the level's number leaves it behind, a pixel or
four off its neighbours.

Where the eye truly wants another distance, the line (or the one above
it) says why: `# qt-spacing: exception -- <why>`. A marker with no reason
does not count.

Reads the source; no Qt needed.
"""

import ast
import re

from ._harness import SOURCE_ROOT

NAME = "the Qt shell's distances are named levels"

# Calls whose arguments are distances.
DISTANCE_CALLS = {"setSpacing", "setContentsMargins", "addSpacing",
                  "insertSpacing", "setHorizontalSpacing",
                  "setVerticalSpacing", "QSpacerItem", "changeSize"}
EXCEPTION = re.compile(r"#\s*qt-spacing:\s*exception\s+--\s*\S")
# Where the levels are made: their numbers are the point of the file.
HOME = "ui_qt/spacing.py"

# Text a fault adds, as (path, source): the scan reads these too.
_EXTRA = []


def _sources():
    files = sorted((SOURCE_ROOT / "ui_qt").glob("*.py"))
    files.append(SOURCE_ROOT / "czn_optimizer_qt.py")
    for path in files:
        rel = path.relative_to(SOURCE_ROOT).as_posix()
        if rel != HOME:
            yield rel, path.read_text(encoding="utf-8")
    yield from _EXTRA


def _literal(node):
    """Whether `node` is a number written in place."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        node = node.operand
    return (isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool))


def _called(node):
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return None


def scan(rel, text):
    """The unnamed distances in one file's source."""
    out = []
    lines = text.splitlines()
    for node in ast.walk(ast.parse(text, rel)):
        if not isinstance(node, ast.Call) or _called(node) not in \
                DISTANCE_CALLS:
            continue
        args = list(node.args) + [k.value for k in node.keywords]
        if not any(_literal(a) for a in args):
            continue
        here = lines[node.lineno - 1]
        above = lines[node.lineno - 2] if node.lineno > 1 else ""
        if EXCEPTION.search(here) or EXCEPTION.search(above):
            continue
        out.append(f"{rel}:{node.lineno}: {_called(node)} is given a "
                   f"number; use a level from ui_qt.spacing (or mark "
                   f"the line '# qt-spacing: exception -- <why>')")
    return out


def run():
    failures = []
    for rel, text in _sources():
        failures.extend(scan(rel, text))
    # The scan itself: a marked line passes, an unmarked one does not.
    marked = ("layout.setSpacing(3)  "
              "# qt-spacing: exception -- the icon's own padding\n")
    bare = "layout.setSpacing(3)  # qt-spacing: exception\n"
    if scan("<marked>", marked):
        failures.append("a line marked '# qt-spacing: exception -- <why>' "
                        "is still reported: no exception can be made")
    if not scan("<bare>", bare):
        failures.append("an exception marker with no reason is accepted")
    return failures


def _literal_spacing():
    _EXTRA.append(("ui_qt/fault.py", "row = hbox()\nrow.setSpacing(6)\n"))


def _literal_margins():
    _EXTRA.append(("ui_qt/fault.py",
                   "box.setContentsMargins(0, 4, 0, 4)\n"))


def _literal_spacer():
    _EXTRA.append(("ui_qt/fault.py",
                   "box.addItem(QSpacerItem(12, 0))\n"))


def _keyword_spacer():
    _EXTRA.append(("ui_qt/fault.py",
                   "box.addSpacing(size=-2)\n"))


FAULTS = [
    ("a number in setSpacing", _literal_spacing, None, None,
     "setSpacing is given a number"),
    ("numbers in setContentsMargins", _literal_margins, None, None,
     "setContentsMargins is given a number"),
    ("a number in a spacer", _literal_spacer, None, None,
     "QSpacerItem is given a number"),
    ("a negative number by keyword", _keyword_spacer, None, None,
     "addSpacing is given a number"),
    ("the marker's reason not required",
     "checks.check_qt_spacing_names:EXCEPTION",
     r"exception\s+--\s*\S", r"exception",
     "no reason is accepted"),
]
