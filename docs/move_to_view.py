"""Move a tab module's toolkit-free definitions into a view module
(`plan_qt_port.md` phase 0).

    python docs/move_to_view.py <tab.py> <view.py> [--keep NAME ...]
                                [--doc "view docstring"] [--write]

Without --write it prints what would move and what stays, and why.

**What stays in the tab.** A top-level statement stays when it uses
anything imported from tkinter or the UI package (`ui`, or a relative
import), when it uses or defines a name that stays, when it or the
comment above it carries a spacing marker, or when it defines a name
given with --keep (other layout constants: pixels, fonts, timings). That
is applied until nothing changes, so what moves never reaches the
toolkit, and `check_views_are_plain` holds the result. Imports, the
module docstring and `if __name__` blocks stay.

**What moves** goes to the view module in its original order, each
statement with the comments and blank lines above it. The view gets the
tab's imports its code uses; the tab imports from the view the names its
remaining code uses, and drops imports nothing left uses.

**Refused**: a kept statement that declares `global` a name that moves
(it would write the tab's copy, not the view's), and a view module that
already exists.

**Consumers**, after the move, with `--consumers [--write] [--skip
FILE ...]`: every `from <tab> import ...` in the repository is split
between the tab and the view; an alias of the tab module whose every use
names something the view holds is bound to the view instead; and FAULTS
strings `"ui.tabs.<tab>:<name>` naming a moved definition are pointed at
the view. An alias used for both modules is printed as a HAND line, to
split by hand. Prose (comments, Markdown) is left for a `grep`.

A monkeypatch must land on the module whose code CALLS the name: a
moved function patched on the view reaches the view's callers, and the
tab's kept code, which calls through its own `from views... import`
binding, needs the tab patched. The tool does not decide this: look
over each check that assigns to a moved name on either module.
"""

import argparse
import ast
import sys
from pathlib import Path

TOOLKIT_MODULES = ("tkinter", "_tkinter", "ui")
# Split so this file's own source carries no marker the spacing checks
# would try to pair with widget code.
SPACING_MARK = "# " + "spacing:"


def _statements(tree):
    """Each top-level statement as (node, first line, last line), the
    first line taking in the comments and blank lines above it (0-based,
    inclusive)."""
    out = []
    prev_end = 0
    for node in tree.body:
        out.append((node, prev_end, node.end_lineno - 1))
        prev_end = node.end_lineno
    return out


def _defined(node):
    names = set()
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        names.add(node.name)
    elif isinstance(node, ast.Assign):
        for t in node.targets:
            for n in ast.walk(t):
                if isinstance(n, ast.Name):
                    names.add(n.id)
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        if isinstance(node.target, ast.Name):
            names.add(node.target.id)
    elif isinstance(node, (ast.If, ast.Try, ast.For, ast.While, ast.With)):
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                names.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                names.add(n.name)
    return names


def _used(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _globals_declared(node):
    return {name for n in ast.walk(node) if isinstance(n, ast.Global)
            for name in n.names}


def _is_toolkit_import(node):
    if isinstance(node, ast.ImportFrom):
        if node.level:
            return True
        return (node.module or "").split(".")[0] in TOOLKIT_MODULES
    return any(a.name.split(".")[0] in TOOLKIT_MODULES for a in node.names)


def _import_names(node):
    """{bound name: alias node} for an import statement."""
    out = {}
    for a in node.names:
        if isinstance(node, ast.Import):
            out[a.asname or a.name.split(".")[0]] = a
        else:
            out[a.asname or a.name] = a
    return out


def _import_text(node, keep):
    """The import statement, limited to the bound names in `keep`."""
    aliases = [a for name, a in _import_names(node).items() if name in keep]
    if not aliases:
        return None
    parts = [a.name + (f" as {a.asname}" if a.asname else "") for a in aliases]
    if isinstance(node, ast.Import):
        return "\n".join(f"import {p}" for p in parts)
    head = f"from {'.' * node.level}{node.module or ''} import "
    one = head + ", ".join(parts)
    if len(one) <= 79:
        return one
    return head + "(\n" + "".join(f"    {p},\n" for p in parts) + ")"


def plan(text, keep_names):
    tree = ast.parse(text)
    lines = text.split("\n")
    stmts = _statements(tree)
    imports, others = [], []
    for item in stmts:
        node = item[0]
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(item)
        elif (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
              and isinstance(node.value.value, str) and node is tree.body[0]):
            imports.append(item)          # the docstring: stays, in place
        else:
            others.append(item)

    toolkit_names = set()
    for node, _a, _b in imports:
        if isinstance(node, (ast.Import, ast.ImportFrom)) \
                and _is_toolkit_import(node):
            toolkit_names |= set(_import_names(node))

    stays = {}           # statement index -> reason
    defines = [_defined(n) for n, _a, _b in others]
    uses = [_used(n) for n, _a, _b in others]
    for i, (node, first, last) in enumerate(others):
        if isinstance(node, ast.If) and "__name__" in _used(node.test):
            stays[i] = "an `if __name__` block"
        elif any(SPACING_MARK in line for line in lines[first:last + 1]):
            # The spacing checks pair each marker with the widget code
            # around it, in the tab.
            stays[i] = "a spacing marker"
        elif defines[i] & set(keep_names):
            stays[i] = f"--keep {min(defines[i] & set(keep_names))}"
        elif uses[i] & toolkit_names:
            stays[i] = f"uses {min(uses[i] & toolkit_names)}"
    changed = True
    while changed:
        changed = False
        staying = set().union(*(defines[i] for i in stays)) if stays else set()
        for i in range(len(others)):
            if i in stays:
                continue
            if defines[i] & staying:
                stays[i] = (f"defines {min(defines[i] & staying)}, "
                            "which stays")
                changed = True
            elif uses[i] & staying - defines[i]:
                stays[i] = f"uses {min(uses[i] & staying - defines[i])}"
                changed = True

    moving = [i for i in range(len(others)) if i not in stays]
    moved_names = set().union(*(defines[i] for i in moving)) if moving else set()
    problems = []
    for i in stays:
        clash = _globals_declared(others[i][0]) & moved_names
        if clash:
            problems.append(f"line {others[i][0].lineno}: a kept statement "
                            f"declares global {sorted(clash)}, which moves")
    return {"lines": lines, "imports": imports, "others": others,
            "stays": stays, "moving": moving, "defines": defines,
            "uses": uses, "moved_names": moved_names,
            "toolkit_names": toolkit_names, "problems": problems}


def _region(lines, a, b):
    return "\n".join(lines[a:b + 1])


def build(p, view_module, doc):
    lines, others = p["lines"], p["others"]
    moved_uses = set().union(*(p["uses"][i] for i in p["moving"])) \
        if p["moving"] else set()
    kept_idx = [i for i in range(len(others)) if i not in p["moving"]]
    kept_uses = set().union(*(p["uses"][i] for i in kept_idx)) \
        if kept_idx else set()

    # The view: docstring, the imports its code uses, the moved code.
    view_imports = []
    for node, _a, _b in p["imports"]:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if _is_toolkit_import(node):
            continue
        t = _import_text(node, moved_uses)
        if t:
            view_imports.append(t)
    body = []
    for i in p["moving"]:
        node, a, b = others[i]
        body.append(_region(lines, a, b))
    view = f'"""{doc}\n"""\n\n' + "\n".join(view_imports) + "\n" \
        + "\n".join(body).rstrip("\n") + "\n"

    # The tab: its imports less what nothing kept uses, the view's names
    # it still needs, and what stays.
    from_view = sorted(p["moved_names"] & kept_uses)
    out = []
    last_import_end = None
    for node, a, b in p["imports"]:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = _import_names(node)
            still = {n for n in names if n in kept_uses}
            if still == set(names):
                out.append(_region(lines, a, b))
            elif still:
                lead = _region(lines, a, node.lineno - 2) if node.lineno - 1 > a \
                    else None
                if lead:
                    out.append(lead)
                out.append(_import_text(node, still))
            last_import_end = len(out)
        else:
            out.append(_region(lines, a, b))
    if from_view:
        head = f"from views.{view_module} import "
        one = head + ", ".join(from_view)
        out.insert(last_import_end or len(out),
                   one if len(one) <= 79 else
                   head + "(\n" + "".join(f"    {n},\n" for n in from_view)
                   + ")")
    for i in kept_idx:
        node, a, b = others[i]
        out.append(_region(lines, a, b))
    tail = "\n".join(lines[others[-1][2] + 1:]) if others else ""
    tab = "\n".join(out).rstrip("\n") + "\n" + tail.lstrip("\n")
    if not tab.endswith("\n"):
        tab += "\n"
    return view, tab


# ---------------------------------------------------------- consumers

REPO = Path(__file__).resolve().parent.parent
CONSUMER_ROOTS = ("checks", "docs", "Vribbels")
NOT_CONSUMERS = ("Vribbels/snapshots/", "Vribbels/dist/", "Vribbels/build/",
                 "Vribbels/settings/")


def _top_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= _defined(node)
    return names


def _scopes(tree):
    """{node: the function (or module) it is in}."""
    scope_of = {}

    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            scope_of[child] = scope
            visit(child, child if isinstance(
                child, (ast.FunctionDef, ast.AsyncFunctionDef)) else scope)

    visit(tree, tree)
    return scope_of


def _statement_text(indent, text, tail):
    lines = text.split("\n")
    return "\n".join(indent + line if line else line for line in lines) + tail


def consumers(tab_path, view_path, write, skip=()):
    """Point every reference to a moved name at the view: `from <tab>
    import ...` is split in two, an alias of the tab module whose every
    use is a moved name is bound to the view instead, and check FAULTS
    naming `"<tab module>:<moved name>` are re-pointed. An alias used for
    both is reported for a hand fix, as are mentions in prose."""
    tab_mod = ".".join(tab_path.resolve().relative_to(REPO / "Vribbels")
                       .with_suffix("").parts)
    view_mod = ".".join(view_path.resolve().relative_to(REPO / "Vribbels")
                        .with_suffix("").parts)
    tab_leaf = tab_mod.rsplit(".", 1)[1]
    tab_pkg = tab_mod.rsplit(".", 1)[0]
    view_leaf = view_mod.rsplit(".", 1)[1]
    view_pkg = view_mod.rsplit(".", 1)[0]
    moved = _top_names(view_path)
    # What the view module answers to: its own names and its imports.
    view_has = moved | {n for node in ast.parse(view_path.read_text(
        encoding="utf-8")).body if isinstance(node, (ast.Import, ast.ImportFrom))
        for n in _import_names(node)}
    files = []
    for root in CONSUMER_ROOTS:
        for f in sorted((REPO / root).rglob("*.py")):
            rel = f.relative_to(REPO).as_posix()
            if rel.startswith(NOT_CONSUMERS) or rel in skip or f.resolve() in (
                    tab_path.resolve(), view_path.resolve()):
                continue
            files.append(f)
    hand = []
    total = 0
    for f in files:
        raw = f.read_bytes().decode("utf-8")
        if tab_leaf not in raw:
            continue
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        tree = ast.parse(text)
        lines = text.split("\n")
        edits = []                         # (first, last, new) 0-based
        # An alias lives in the function that imports it (or the module):
        # the same name can be another tab's module in the next function.
        scope_of = _scopes(tree)
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                rel_tab = (node.level == 1 and node.module == tab_leaf
                           and f.parent == tab_path.parent)
                if node.module == tab_mod or rel_tab:
                    names = [a for a in node.names if a.name in moved]
                    if not names:
                        continue
                    rest = [a for a in node.names if a.name not in moved]
                    src = "." + tab_leaf if rel_tab else tab_mod
                    new = []
                    for mod, group in ((src, rest), (view_mod, names)):
                        if not group:
                            continue
                        parts = [a.name + (f" as {a.asname}" if a.asname
                                           else "") for a in group]
                        head = f"from {mod} import "
                        one = head + ", ".join(parts)
                        new.append(one if len(one) + node.col_offset <= 79
                                   else head + "(\n" + "".join(
                                       f"    {p},\n" for p in parts) + ")")
                    first = lines[node.lineno - 1]
                    indent = first[:node.col_offset]
                    tail = lines[node.end_lineno - 1][node.end_col_offset:]
                    edits.append((node.lineno - 1, node.end_lineno - 1,
                                  _statement_text(indent, "\n".join(new),
                                                  tail)))
                elif node.module == tab_pkg:
                    for a in node.names:
                        if a.name == tab_leaf:
                            aliases[(a.asname or a.name, node)] = \
                                scope_of[node]
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.name == tab_mod and a.asname:
                        aliases[(a.asname, node)] = scope_of[node]
        for (alias, node), scope in aliases.items():
            # Its scope, and every function handed it as a parameter of
            # the same name (`_rows(ct, gc)`).
            reach = [scope] + [
                fn for fn in ast.walk(tree)
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                and alias in {a.arg for a in fn.args.args + fn.args.kwonlyargs}]
            attrs = {n.attr for where in reach for n in ast.walk(where)
                     if isinstance(n, ast.Attribute)
                     and isinstance(n.value, ast.Name) and n.value.id == alias}
            if not attrs & moved:
                continue
            if attrs - view_has:
                hand.append(f"{f.relative_to(REPO)}:{node.lineno}: `{alias}` "
                            f"uses moved {sorted(attrs & moved)} and kept "
                            f"{sorted(attrs - view_has)}")
                continue
            if len(node.names) != 1:
                hand.append(f"{f.relative_to(REPO)}:{node.lineno}: `{alias}` "
                            f"is one of several names in its import")
                continue
            indent = lines[node.lineno - 1][:node.col_offset]
            tail = lines[node.end_lineno - 1][node.end_col_offset:]
            new = (f"from {view_pkg} import {view_leaf}"
                   + (f" as {alias}" if alias != view_leaf else ""))
            edits.append((node.lineno - 1, node.end_lineno - 1,
                          _statement_text(indent, new, tail)))
        count = len(edits)
        for first, last, new in sorted(edits, reverse=True):
            lines[first:last + 1] = new.split("\n")
        text2 = "\n".join(lines)
        fault_old = f'"{tab_mod}:'
        pieces = text2.split(fault_old)
        for k in range(1, len(pieces)):
            rest = pieces[k]
            if rest.startswith('"'):
                # "<module>:"\n    "<name>..." -- the name in the next
                # literal of an implicit concatenation.
                rest = rest[1:].lstrip().lstrip('"')
            name = rest.split(".", 1)[0].split('"', 1)[0]
            if name in moved:
                pieces[k] = "\0" + pieces[k]
                count += 1
        text2 = pieces[0] + "".join(
            (f'"{view_mod}:' + p[1:]) if p.startswith("\0")
            else (fault_old + p) for p in pieces[1:])
        if count:
            total += count
            print(f"  {count:>3}  {f.relative_to(REPO)}")
            compile(text2, str(f), "exec")
            if write:
                f.write_bytes((text2.replace("\n", "\r\n") if crlf
                               else text2).encode("utf-8"))
    print(f"{total} rewrite(s)" + ("" if write else " (dry run)"))
    for line in hand:
        print("HAND:", line)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("tab")
    ap.add_argument("view")
    ap.add_argument("--keep", nargs="*", default=[])
    ap.add_argument("--doc", default="What the tab shows, without a toolkit.")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--skip", nargs="*", default=[],
                    help="with --consumers: files (repo-relative, /) to "
                         "leave alone, such as ones another session has open")
    ap.add_argument("--consumers", action="store_true",
                    help="after a move: point the repository's references "
                         "to moved names at the view")
    args = ap.parse_args(argv)
    tab_path, view_path = Path(args.tab), Path(args.view)
    if args.consumers:
        return consumers(tab_path, view_path, args.write, args.skip)
    text = tab_path.read_bytes().decode("utf-8")
    if "\r" in text:
        sys.exit(f"{tab_path} has CR line endings; this tool writes LF only")
    p = plan(text, args.keep)
    for i, (node, _a, _b) in enumerate(p["others"]):
        names = ", ".join(sorted(p["defines"][i])) or type(node).__name__
        if i in p["stays"]:
            print(f"  stays  {node.lineno:>5}  {names}  ({p['stays'][i]})")
    print(f"{len(p['moving'])} statement(s) move, defining "
          f"{len(p['moved_names'])} name(s); {len(p['stays'])} stay")
    for problem in p["problems"]:
        print("REFUSED:", problem)
    if p["problems"]:
        return 1
    if not args.write:
        return 0
    if view_path.exists():
        sys.exit(f"{view_path} exists; move into a new module only")
    view, tab = build(p, view_path.stem, args.doc)
    compile(view, str(view_path), "exec")
    compile(tab, str(tab_path), "exec")
    view_path.write_bytes(view.encode("utf-8"))
    tab_path.write_bytes(tab.encode("utf-8"))
    print(f"wrote {view_path} ({view.count(chr(10))} lines) and "
          f"{tab_path} ({tab.count(chr(10))} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
