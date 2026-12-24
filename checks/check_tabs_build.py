"""Every tab must survive being built.

`compileall` proves a file parses. Importing it proves its module body
runs. NEITHER touches the inside of `setup_ui`, where the widgets are
actually made -- so a name that went missing there is invisible to both
and surfaces as a traceback on the next launch, with the window never
appearing.

This builds each tab against a withdrawn Tk root and a real AppContext.
It catches the whole class: undefined names, wrong widget options, a
constant deleted from under a caller.

Settings managers are pointed at a COPY of `Vribbels/settings/`. Building
a tab is not reliably read-only, and the maintainer's own state is not
something a check may write through.

Skips itself where Tk cannot open a display.

It also guards the `winfo_id()` call in `make_checkbox`, which reads as
dead code -- its return value is discarded -- and is the only thing
stopping a gridful of checkboxes flashing light grey the first time
their tab is shown. Nothing about losing it is visible from a headless
run, so the guard is on the source rather than on behaviour.

And it guards the other piece of `ui/utils/` that looks like reflection
waiting to be deleted: the loop copying a wrapper frame's geometry
methods onto the Text `make_scrolled_text` returns. Without it a
caller's `.pack()` packs the bare Text and the scrollbar is never
placed.
"""

import ast
import contextlib
import re
import shutil
import tempfile
from itertools import pairwise as _pairwise
from pathlib import Path

from types import SimpleNamespace

from ._harness import (add_source_to_path, SOURCE_ROOT, Skip,
                       destroy_root, newest_snapshot, note)

NAME = "tabs build"

# About is static and out of the spacing work's scope, but it is cheap
# to build and a missing name would break the notebook the same way, so
# it is here too.
TAB_ATTRS = ("SetupTab", "CaptureTab", "InventoryTab", "OptimizerTab",
             "HeroesTab", "ScoringTab", "MaterialsTab",
             "ChecklistTab", "DisasterTab", "GachaHistoryTab", "EpioneTab",
             "ReadjustTab")


def _make_checkbox_forces_its_window():
    """True if make_checkbox still calls winfo_id() on the widget."""
    tree = ast.parse((SOURCE_ROOT / "ui" / "utils" / "checkbox.py")
                     .read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "make_checkbox":
            return any(
                isinstance(call.func, ast.Attribute)
                and call.func.attr == "winfo_id"
                for call in ast.walk(node)
                if isinstance(call, ast.Call)
            )
    return False


def _scrolled_text_packs_the_pair(root, colors):
    """Why the caller's `.pack()` has to reach the wrapper, not the Text.

    `make_scrolled_text` hands back the Text, so `.pack()` on it would
    put the bare Text in the panel and leave the scrollbar unplaced --
    the wrapper never sized, nothing on screen. What prevents that is a
    loop copying the wrapper's geometry methods onto the Text, which
    reads like tidy-up-able reflection and is the whole mechanism.

    Returns a complaint, or None.
    """
    import tkinter as tk
    from tkinter import ttk
    from ui.utils.scrolled_text import make_scrolled_text

    parent = ttk.Frame(root)
    widget = make_scrolled_text(parent, colors, height=2)
    widget.pack(fill=tk.BOTH, expand=True)
    try:
        packed = parent.pack_slaves()
        if len(packed) != 1 or packed[0].winfo_class() != "TFrame":
            return (
                "make_scrolled_text's .pack() no longer packs the wrapper "
                "frame -- the scrollbar goes unplaced and the panel shows "
                "nothing. See the geometry-method copy in "
                "ui/utils/scrolled_text.py."
            )
        inside = sorted(w.winfo_class() for w in packed[0].winfo_children())
        if inside != ["TScrollbar", "Text"]:
            return (
                f"a scrolled text's wrapper holds {inside} rather than a "
                "Text and a TScrollbar. Every scrollbar in the app is a "
                "ttk one so the TScrollbar style paints them all; a tk "
                "Scrollbar ignores it and paints classic grey."
            )
    finally:
        parent.destroy()
    return None


def _percent_fields_are_clamped(tab):
    """The 0-100 fields must hold a TYPED value in range.

    A `tk.Spinbox`'s `from_`/`to` bound its buttons and its wheel, not
    its text: 500 and -7 both reach the variable through a `from_=0,
    to=100` spinbox. Nothing about that is visible until a bad number
    reaches the optimizer, so it is guarded here.

    The BINDING cannot be exercised -- Tk will not deliver a key event
    to an unmapped widget -- so this calls the handler the binding calls
    and checks the wiring separately.
    """
    import tkinter as tk
    failures = []

    def spin_for(var):
        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        name = str(var)
        for w in walk(tab.get_frame()):
            if (w.winfo_class() == "Spinbox"
                    and str(w.cget("textvariable")) == name):
                return w
        return None

    # One of each shape: a percent capped at 100, a percent that is not
    # (CDmg runs past it in game), an integer with a small range, and a
    # field that takes negatives.
    cases = [("CRate", tab.have_at_least_vars.get("CRate")),
             ("CDmg", tab.have_at_least_vars.get("CDmg")),
             ("Max Flex Slots", tab.max_flex_slots_var),
             ("Avg Card DMG%", tab.avg_card_dmg_pct_var)]
    shares = list(tab.set_effect_pct_vars.items())
    if shares:
        cases.append((f"set share {shares[0][0]}", shares[0][1]))

    for label, var in cases:
        if var is None:
            failures.append(f"no variable behind {label}; the clamp cannot "
                            f"be checked and may have gone with it")
            continue
        spin = spin_for(var)
        if spin is None:
            failures.append(f"no Spinbox bound to {label}'s variable")
            continue
        bound = spin.bind()
        for seq in ("<Key-Return>", "<FocusOut>"):
            if seq not in bound:
                failures.append(
                    f"{label}'s spinbox has no {seq} binding, so nothing "
                    f"clamps what is TYPED into it -- from_/to bound the "
                    f"buttons only. See _clamp_on_commit."
                )
        before = var.get()
        lo, hi = float(spin.cget("from")), float(spin.cget("to"))
        for typed in (500, -7):
            var.set(typed)
            tab._commit_clamp(spin, var)
            got = var.get()
            want = type(got)(min(max(typed, lo), hi))
            if got != want:
                failures.append(
                    f"{label} holds {got} after {typed} was entered, not "
                    f"{want} -- its own declared range is {lo} to {hi}. "
                    f"The clamp reads from_/to off the widget, so either "
                    f"it is not wired here or the range is not what the "
                    f"field means."
                )
        # Text that is not a number at all cannot be clamped toward a
        # bound, so it goes back to the last value the field held.
        state = {"good": before}
        spin.delete(0, tk.END)
        spin.insert(0, "abc")
        tab._commit_clamp(spin, var, state)
        try:
            got = var.get()
        except tk.TclError:
            got = "still not a number"
        if got != before:
            failures.append(
                f"{label} holds {got!r} after 'abc' was entered, not the "
                f"{before} it held before. Non-numeric text has no bound "
                f"to snap to, so the field has to go back to what it had."
            )
        var.set(before)
    return failures


def _log_preset_columns_leave_the_gap(tab):
    """The preset checklist packs as many columns as fit, and no more.

    The names in it are the USER's presets, so a stated column count is
    right for one person's presets and wrong for the next: too many and
    the last one clips against the panel edge, too few and a third of
    the panel is empty. `LOG_PRESET_COLUMN_GAP` is the floor the count
    is solved against.

    A column costs its OWN widest name, so a count that does not fit
    does not mean a larger one cannot -- which is why the ceiling here
    is "no larger count fits" rather than "the next one does not".
    Pricing every column at the longest name in the whole list is the
    mistake this guards: it refused six columns of names that fit in
    ninety per cent of the panel.

    Checked at several widths rather than the current one, because the
    panel takes whatever the left column does not and the maintainer's
    window is only one of those widths.

    Returns a list of complaints.
    """
    from ui.tabs.capture_tab import LOG_PRESET_COLUMN_GAP

    def need(widths, columns):
        """What those columns cost -- stated here, not imported.

        Importing the module's own pricing would make this check agree
        with the solver by construction: both would be wrong together
        and nothing would say so.
        """
        per = [max(widths[c::columns]) for c in range(columns)
               if widths[c::columns]]
        return sum(per) + max(0, len(per) - 1) * LOG_PRESET_COLUMN_GAP

    class _Width:
        """A frame of a stated width, for the solver alone."""

        def __init__(self, width):
            self.width = width

        def winfo_width(self):
            return self.width

        def update_idletasks(self):
            pass

    out = []
    gap = LOG_PRESET_COLUMN_GAP
    # A uniform list, a spread like a real roster's, and one name far
    # longer than the rest -- the case where per-column pricing and
    # widest-times-count differ most.
    lists = {
        "uniform": [120] * 12,
        "spread": [40, 189, 55, 136, 72, 173, 51, 149, 64, 176, 43, 157],
        "one long": [50] * 11 + [300],
    }
    for label, widths in lists.items():
        for width in (150, 320, 640, 1028, 1600):
            n = tab._log_preset_columns(_Width(width), widths)
            if n < 1 or n > len(widths):
                out.append(f"the solver asked for {n} columns of "
                           f"{label} names at width={width}")
                continue
            used = need(widths, n)
            if n > 1 and used > width:
                out.append(
                    f"{n} columns of {label} names need {used}px at a width "
                    f"of {width}px. The count has to leave {gap}px between "
                    f"columns, so the last column clips instead."
                )
            wider = [m for m in range(n + 1, len(widths) + 1)
                     if need(widths, m) <= width]
            if wider:
                out.append(
                    f"{n} columns of {label} names at a width of {width}px "
                    f"wastes the panel: {max(wider)} fit in "
                    f"{need(widths, max(wider))}px."
                )
    return out


def _weight_fields_are_clamped(tab):
    """A Gear Score weight must hold a TYPED value in range.

    Same exposure as the Optimizer's fields and a worse blast radius: a
    weight reaches every Gear Score in the app, so a typed 1e9 skews the
    Memory Fragments list, the Combatants totals and the Optimizer's
    candidate filter at once.

    The range is deliberately wide rather than 0-5, because a NEGATIVE
    weight marks a stat harmful and the panel's own text says so -- a
    clamp that undid those would be worse than none. What it exists for
    is the far ends and text that is not a number.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.utils.spinbox_clamp import commit_clamp

    def walk(w):
        yield w
        for c in w.winfo_children():
            yield from walk(c)

    out = []
    stat = next(iter(tab.stat_weight_vars), None)
    if stat is None:
        return ["ScoringTab has no stat weight variables at all"]
    var = tab.stat_weight_vars[stat]
    spin = next((w for w in walk(tab.get_frame())
                 if w.winfo_class() == "Spinbox"
                 and str(w.cget("textvariable")) == str(var)), None)
    if spin is None:
        return [f"no Spinbox bound to the {stat} weight"]

    bound = spin.bind()
    for seq in ("<Key-Return>", "<FocusOut>"):
        if seq not in bound:
            out.append(
                f"the {stat} weight has no {seq} binding, so nothing clamps "
                f"what is TYPED into it -- from_/to bound the buttons only."
            )
    lo, hi = float(spin.cget("from")), float(spin.cget("to"))
    if lo >= 0:
        out.append(
            f"the {stat} weight declares from_={lo}, so the clamp would "
            f"snap every NEGATIVE weight to it. Marking a stat harmful is "
            f"a documented feature of this panel."
        )
    for typed, want in ((-3.0, -3.0), (1e9, hi), (-1e9, lo)):
        var.set(typed)
        commit_clamp(spin, var, tab.colors, tab.root, {"good": 1.0})
        if var.get() != want:
            out.append(
                f"the {stat} weight holds {var.get()} after {typed} was "
                f"entered, not {want}, against its declared {lo}..{hi}"
            )
    state = {"good": 1.0}
    spin.delete(0, tk.END)
    spin.insert(0, "abc")
    commit_clamp(spin, var, tab.colors, tab.root, state)
    try:
        got = var.get()
    except tk.TclError:
        got = "still not a number"
    if got != 1.0:
        out.append(
            f"the {stat} weight holds {got!r} after 'abc' was entered. Text "
            f"that is not a number cannot be clamped toward a bound, so the "
            f"field goes back to what it last held."
        )
    var.set(1.0)
    return out


def _character_card_lines_fit():
    """The Character card's node block keeps its columns.

    **A node line is tab-stopped, so its width is its last STOP plus
    what follows, not the sum of its words.** No column may reach past
    the next stop: a column that does is not overlapped, it pushes the
    rest of the line right, and the block's alignment goes with it on
    that line alone.

    The level stop is a RIGHT one, so the pair that has to clear it is
    a REAL ROW's label and value together -- not the widest label and
    the widest value, which sit on different rows.

    Whether every line fits the PANEL is `check_character_card_scales`,
    which renders them at every scale.

    Returns a list of complaints.
    """
    from tkinter import font as tkfont
    from game_data.characters import POTENTIAL_NODES
    from ui.tabs.heroes_tab import CHAR_NODE_TAB_DESC, CHAR_NODE_TAB_LEVEL
    from views.heroes import (
        CHAR_NODE_TAKEN,
        CHAR_NODE_UNTAKEN,
        CHAR_SUBLIST_INDENT,
    )

    measure = tkfont.nametofont("TkDefaultFont").measure
    out = []
    pair = ("", 0)

    for node in POTENTIAL_NODES:
        label = f"{CHAR_SUBLIST_INDENT}Node {node.shown}:"
        levels = ((CHAR_NODE_TAKEN, CHAR_NODE_UNTAKEN)
                  if node.max_level == 1
                  else tuple(str(v) for v in range(node.max_level + 1)))
        for level in levels:
            width = measure(label) + measure(level)
            if width > pair[1]:
                pair = (f"{label}{level}", width)

    if pair[1] > CHAR_NODE_TAB_LEVEL:
        out.append(
            f"the node block's widest name-and-level row is {pair[1]}px "
            f"({pair[0]!r}) against the level column's right stop at "
            f"{CHAR_NODE_TAB_LEVEL}. A row that does not fit before its "
            f"stop pushes the rest of the line right instead of "
            f"overlapping, so that line alone comes out of the columns."
        )
    if CHAR_NODE_TAB_DESC <= CHAR_NODE_TAB_LEVEL:
        out.append(
            f"the description stop is at {CHAR_NODE_TAB_DESC}, not past "
            f"the level column's right stop at {CHAR_NODE_TAB_LEVEL}. "
            f"Every level ends on that stop, so a description starting at "
            f"or before it is pushed right on every line."
        )
    return out


def _show_missing_adds_rather_than_replaces(tab):
    """`Show missing characters` ADDS to the roster, never swaps it.

    Three ways it goes wrong quietly:

    * building the roster from `CHARACTERS` alone instead of unioning
      with it drops any combatant the capture knows and this build does
      not -- a release without a table entry yet, which is exactly when
      the list matters most.
    * a missing row has no capture data, so every number on it is a
      placeholder. Showing a real-looking 0 for Level or Affinity reads
      as an owned combatant at rock bottom.
    * a new Element in `ATTRIBUTE_COLORS` with no dimmed variant leaves
      its missing rows on Tk's default foreground, which on this theme
      is near-invisible.

    Skips itself with no roster.

    Returns a list of complaints.
    """
    from game_data.characters import ATTRIBUTE_COLORS
    from views.heroes import HERO_TAG_MISSING, HERO_TAG_UNKNOWN

    out = []
    for element in list(ATTRIBUTE_COLORS) + [HERO_TAG_UNKNOWN]:
        if not tab.hero_tree.tag_configure(HERO_TAG_MISSING + element,
                                           "foreground"):
            out.append(
                f"no dimmed row colour for {element!r}. A missing row wears "
                f"one tag and one colour, so without it the row falls back "
                f"to the theme's default foreground."
            )

    if tab.show_missing_var is None:
        return out + ["HeroesTab has no `Show missing characters` variable"]

    from models.character_info import CharacterInfo

    # A combatant the CAPTURE knows and CHARACTERS does not -- a release
    # without a table entry yet. Planted rather than hoped for: in a
    # roster where every owned combatant happens to be in CHARACTERS,
    # replacing the set and unioning it give the same answer, and the
    # bug this is about would pass.
    # ASCII, because it reaches a failure message and those print to
    # a cp932 console.
    unknown = "<uncaptured probe>"
    was = tab.show_missing_var.get()
    tab.optimizer.character_info[unknown] = CharacterInfo(
        res_id=0, name=unknown)
    try:
        tab.show_missing_var.set(False)
        tab.refresh_heroes()
        owned = {h["name"] for h in tab.hero_data_list}
        if not owned:
            return out

        tab.show_missing_var.set(True)
        tab.refresh_heroes()
        shown = {h["name"] for h in tab.hero_data_list}
        if not owned <= shown:
            out.append(
                f"turning it on DROPPED {sorted(owned - shown)}. The roster "
                f"is the union of what the capture holds with CHARACTERS, "
                f"never CHARACTERS alone."
            )
        for row in tab.hero_data_list:
            if not row.get("missing"):
                continue
            index = tab.hero_data_list.index(row)
            values = tab.hero_tree.item(str(index), "values")
            wrong = [c for c in (4, 5, 6) if values[c] != "-"]
            if wrong:
                out.append(
                    f"{row['name']} is missing but reads "
                    f"{[values[c] for c in wrong]} for Level/Ego/Affinity. "
                    f"There is no capture data behind those, so a number "
                    f"there reads as an owned combatant at rock bottom."
                )
            break
    finally:
        tab.optimizer.character_info.pop(unknown, None)
        tab.show_missing_var.set(was)
        tab.refresh_heroes()
    return out


def _combatant_selection_survives_a_rebuild(tab):
    """A rebuilt list must come back to the same combatant.

    `refresh_heroes` clears the tree and rebuilds it, and it runs on
    every live update -- so upgrading one fragment in game would drop
    the selection to row 0 and swap the detail pane out from under the
    reader. It also runs on a re-sort, where landing on row 0 loses the
    combatant being looked at.

    The restore has to be by NAME. An index kept across the rebuild
    lands on whoever took that row, which looks like it worked in a
    roster sorted by name and fails the moment the sort changes.

    Skips itself with no roster: the check needs the maintainer's
    captured data to have two combatants to move between.

    Returns a list of complaints.
    """
    tab.refresh_heroes()
    names = [h["name"] for h in tab.hero_data_list]
    if len(names) < 2:
        return []

    out = []
    target = names[len(names) // 2]
    tab.select_hero_row(names.index(target))

    tab.refresh_heroes()
    got = tab.hero_data_list[tab.selected_hero_index]["name"]
    if got != target:
        out.append(
            f"a rebuild moved the selection from {target!r} to {got!r}. "
            f"`refresh_heroes` has to read the selected NAME before it "
            f"clears the list and find it again afterwards."
        )

    tab.sort_heroes("gs")
    got = tab.hero_data_list[tab.selected_hero_index]["name"]
    if got != target:
        out.append(
            f"re-sorting moved the selection from {target!r} to {got!r}. "
            f"Restoring by index rather than by name does exactly this."
        )
    return out


def _node_lines_carry_the_games_words(tab):
    """Node 7's and Node 5.1's description on the Character card sits
    on its tooltip tag, from just past the level to the line's end --
    the level itself carries none -- and the tip asks for the combatant
    whose card is up. A tag left off puts no tip up and says nothing;
    one left on the last combatant's lines tips the wrong words. The
    words are the client's with `TEXT_FIXES` applied.

    Skips itself with no combatant the game client has words for.

    Returns a list of complaints.
    """
    import game_client
    from game_data import POTENTIAL_NODES
    from game_data.potential_7 import TEXT_FIXES, node_words
    from views import heroes as ht
    for (rid, wire), fixes in TEXT_FIXES.items():
        said = node_words(rid, wire) or ""
        if any(right not in said for _wrong, right in fixes):
            out_of_date = game_client.potential_text(rid, wire)
            return [f"node {wire} of {rid} reads {said!r}, without its "
                    f"TEXT_FIXES: the client's words are {out_of_date!r}. "
                    f"See `node_words` in game_data/potential_7.py."]
    tab.refresh_heroes()
    infos = tab.optimizer.character_info
    names = [h["name"] for h in tab.hero_data_list]
    worded = [n for n in names if infos.get(n) and
              game_client.potential_text(infos[n].res_id, 70)]
    if not worded:
        return []
    out = []
    name = worded[0]
    tab.select_hero_row(names.index(name))
    if tab._card_res_id != infos[name].res_id:
        out.append(f"the Character card's tips would ask for res_id "
                   f"{tab._card_res_id}, not {name}'s "
                   f"{infos[name].res_id}. See `show_hero_details`.")
    text = tab.hero_char_text
    for node in POTENTIAL_NODES:
        if node.wire not in ht.CHAR_NODE_WORDS:
            continue
        prefix = f"{ht.CHAR_SUBLIST_INDENT}Node {node.shown}:\t"
        ranges = text.tag_ranges(ht._node_words_tag(node.wire))
        lines = [(i, line) for i, line in enumerate(
            text.get("1.0", "end-1c").split("\n"), start=1)
            if line.startswith(prefix)]
        want = [f"{lines[0][0]}.{lines[0][1].find(chr(9), len(prefix)) + 1}",
                f"{lines[0][0]}.end"] if lines else []
        got = [str(r) for r in ranges]
        if not lines or len(got) != 2 or text.compare(
                got[0], "!=", want[0]) or text.compare(got[1], "!=", want[1]):
            out.append(f"Node {node.shown} on {name}'s card is tagged "
                       f"{got}, not {want}: its tooltip is missing or "
                       f"covers the wrong text. See `_tag_node_words` in "
                       f"heroes_tab.py.")
    return out


def _an_unequipped_combatant_shows_its_stats(tab):
    """A combatant wearing no Memory Fragments shows its stats on the
    Character card, not a dash for each: its base at its level, its
    partner's, its nodes' and its Affinity's are its stats all the same,
    and the build formula gives them with no fragment in it. A freshly
    pulled combatant is the usual case.

    Notes rather than fails where the snapshot holds no such combatant.

    Returns a list of complaints.
    """
    from views import heroes as ht
    tab.refresh_heroes()
    names = [h["name"] for h in tab.hero_data_list]
    bare = [n for n in names if n in tab.optimizer.character_info
            and not tab.optimizer.characters.get(n)]
    if not bare:
        note("no combatant without Memory Fragments in the snapshot, so "
             "the card's stats without them were not checked")
        return []
    tab.select_hero_row(names.index(bare[0]))
    card = tab.hero_char_text.get("1.0", "end-1c").split("\n")
    out = []
    for stat in ("ATK", "DEF", "HP", "CRate"):
        label = ht.HERO_STAT_DISPLAY[stat] + "\t"
        line = next((ln for ln in card if label in ln), "")
        value = line.split(label, 1)[1].split("\t", 1)[0] if label in line \
            else None
        if not value or value == "-":
            out.append(f"{bare[0]}, wearing no Memory Fragments, shows "
                       f"{stat} as {value!r} on the Character card: the "
                       f"stats without fragments are its stats all the "
                       f"same. See `show_hero_details`.")
    return out


def _a_set_only_the_client_names_shows_by_it(tab):
    """On the Character card, a set the program has no entry for counts
    by the game client's pieces and shows by the client's name, as a
    set the program models does: the card says what is worn, so four
    pieces of a set new in a patch are not `4 Flex`.

    Notes rather than fails where no shipped client set lacks an entry.

    Returns a list of complaints.
    """
    from types import SimpleNamespace
    from game_data import SETS
    from game_data.sets import named_sets, set_name, set_pieces
    lone = sorted(sid for sid in named_sets() if sid not in SETS)
    if not lone:
        note("every set the client names has an entry in sets.py, so a set "
             "only the client names was not looked for on the card")
        return []
    sid, two = lone[0], next(s for s in sorted(SETS)
                             if SETS[s]["pieces"] == 2)
    from views.heroes import sets_text
    gear = ([SimpleNamespace(set_id=sid)] * set_pieces(sid)
            + [SimpleNamespace(set_id=two)] * 2)
    lines = [line.strip() for line
             in sets_text(gear).split("\n") if line.strip()]
    want = sorted([set_name(sid), set_name(two)])
    if lines != want:
        return [f"a combatant wearing {set_pieces(sid)} pieces of set {sid}, "
                f"which only the client names, and 2 of {set_name(two)} "
                f"shows the Sets {lines} on the Character card, not {want}. "
                f"See `views.heroes.sets_text`."]
    return []


def _a_set_only_the_client_names_is_listed(tab):
    """The Memory Fragments tab's Sets filter lists a set the program has
    no entry for by the game client's name, as it does every other: a
    fragment of one carries that name, and with any set unticked a name
    the filter does not list hides its every fragment.

    Notes rather than fails where no shipped client set lacks an entry.

    Returns a list of complaints.
    """
    from game_data import SETS
    from game_data.sets import named_sets, set_name
    lone = sorted(sid for sid in named_sets() if sid not in SETS)
    if not lone:
        note("every set the client names has an entry in sets.py, so the "
             "Sets filter's listing of one only the client names was not "
             "looked for")
        return []
    tab.populate_set_filters()
    missing = [set_name(sid) for sid in lone
               if set_name(sid) not in tab.inv_set_vars]
    if missing:
        return [f"{', '.join(missing)}, named only by the client, is not in "
                f"the Memory Fragments tab's Sets filter: with any set "
                f"unticked, every fragment of it is hidden. See "
                f"`InventoryTab.populate_set_filters`."]
    return []


def _capture_log_find_marks_all(tab):
    """Ctrl+F's box marks every place its text appears, whatever the
    case, a line written while it is open as well; sits over the log's
    Text and not its scrollbar; and closing it clears every mark.

    Returns a list of complaints.
    """
    import ui.tabs.capture_tab as ct
    log = tab.capture_log
    out = []

    def marked():
        ranges = log.tag_ranges(ct.FIND_TAG)
        return [log.get(a, b) for a, b in zip(ranges[::2], ranges[1::2], strict=True)]

    try:
        log.delete("1.0", "end")
        for line in ("Got 3 Orbs", "orb spent", "nothing here",
                     "two ORBs and an orb"):
            tab.capture_log_msg(line)
        bound = {seq for seq in ("<Control-f>", "<Control-F>")
                 if log.bind(seq) and tab._find_entry.bind(seq)}
        if len(bound) != 2:
            out.append(f"Ctrl+F is bound on the log and its box for "
                       f"{sorted(bound)}, not both cases: with Caps Lock "
                       f"on the key arrives as <Control-F>.")
        tab._open_find()
        tab._find_var.set("orb")
        got = marked()
        if len(got) != 4 or {m.lower() for m in got} != {"orb"}:
            out.append(f"searching 'orb' marks {got}, not the four orbs "
                       f"in any case.")
        tab.capture_log_msg("an orb arrives")
        if len(marked()) != 5:
            out.append(f"a line written while the box is open leaves "
                       f"{len(marked())} marks, not 5: it is searched "
                       f"as it lands.")
        # By IDENTITY: the wrapper's `str()` is its frame's path, so a
        # Text and its frame print alike.
        placed_in = tab._find_bar.place_info().get("in")
        if placed_in is not log:
            out.append(f"the Find box is placed in "
                       f"{getattr(placed_in, '_w', placed_in)!r}, not the "
                       f"log's Text {log._w!r}: in the wrapper frame it "
                       f"covers the scrollbar.")
        tab._close_find()
        if marked() or tab._find_bar.winfo_manager():
            out.append("closing the Find box leaves it placed or the "
                       "marks standing.")
    finally:
        tab._find_var.set("")
        tab._find_bar.place_forget()
        log.delete("1.0", "end")
    return out


def _capture_log_is_capped(tab):
    """The Capture Log holds `LOG_MAX_LINES` and drops its oldest in a
    block past that -- a capture left running for days otherwise grows
    it without end, at far more than its text's size a line. A trim that
    takes the last Upgraded line takes its marks too: a rewrite must not
    land at the top of the log, where deleted marks collapse to.

    Returns a list of complaints.
    """
    import ui.tabs.capture_tab as ct
    log = tab.capture_log
    kept = ct.LOG_MAX_LINES, ct.LOG_TRIM_LINES
    ct.LOG_MAX_LINES, ct.LOG_TRIM_LINES = 40, 10
    out = []
    try:
        log.delete("1.0", "end")
        tab.log_upgrade_msg("[LIVE] Upgraded Set Slot IV +3. "
                            "Highest Potential: 21-80 Fast")
        for n in range(60):
            tab.capture_log_msg("line %d" % n)
        lines = int(log.index("end-1c").split(".")[0])
        first = log.get("1.0", "1.end")
        if lines > ct.LOG_MAX_LINES + 1 or first.startswith("[LIVE]"):
            out.append(
                f"with the cap at 40 lines and 61 written, the Capture Log "
                f"holds {lines}, the first reading {first!r}. A capture "
                f"left running grows the log without end.")
        tab.rewrite_last_upgrade_line("rewritten")
        if "rewritten" in log.get("1.0", "end"):
            out.append(
                "an Upgraded line trimmed off the log was still rewritten: "
                "its marks collapsed to the top of the log, and the "
                "rewrite landed there.")
    finally:
        ct.LOG_MAX_LINES, ct.LOG_TRIM_LINES = kept
        log.delete("1.0", "end")
    return out


def _a_rewrite_keeps_its_timing(tab):
    """A rewritten Upgraded line keeps its Debug WS timing. A Log Presets
    or Upgrade Log toggle rewrites the last Upgraded line, and a rewrite
    that dropped the timing left that one line of the log without it --
    the first line of a session, as often as not, since that is when the
    options get tried.

    Returns a list of complaints.
    """
    import time
    from views import capture as ct
    log = tab.capture_log
    now = time.time()
    stamp = {"sent": now - 0.3, "got": now - 0.15, "said": now - 0.149,
             "read": now - 0.148}
    out = []
    try:
        log.delete("1.0", "end")
        tab.log_upgrade_msg("[LIVE] Upgraded Set Slot IV +1. "
                            "Highest Potential: 21-80 Fast", "info", stamp)
        before = log.get("1.0", "1.end")
        tab.rewrite_last_upgrade_line(
            "[LIVE] Upgraded Set Slot IV +1. Highest Potential: 29-54 Fast",
            "info")
        after = log.get("1.0", "1.end")
        lag = before[before.index("  ("):] if "  (" in before else None
        if lag is None or not after.endswith(lag) or "29-54" not in after:
            out.append(
                f"a rewritten Upgraded line reads {after!r}, where it read "
                f"{before!r}: the rewrite must keep the line's timing.")
        elif ct.LAG_TAG not in log.tag_names("1.%d" % (len(after) - 2)):
            out.append("a rewritten Upgraded line's timing lost its colour.")
    finally:
        log.delete("1.0", "end")
    return out


def _capture_log_colours_its_values(tab):
    """The Upgraded line's parts must each keep their own colour.

    Tk breaks a tie between two tags covering one range by the order
    they were CREATED, latest winning. The whole line already carries a
    tag when it is inserted, so a per-word tag created EARLIER is
    silently outranked -- the line goes one flat colour and nothing
    reports it. That is the failure this holds: the value tags are
    defined after the four line tags, and must stay there.

    It also pins the two shapes apart. A range's floor is dim and its
    ceiling is judged against `LOG_VALUE_POOR`; a fragment with no
    upgrades left prints ONE number, which is a ceiling and must not be
    read as a floor.

    And it pins the two item marks, which say opposite things and are
    easy to confuse: an id no table names is dim yellow, a NAME that
    may not stay its item's is red. The red one is the warning, because
    nothing else on the line says the name was a guess.

    Returns a list of complaints.
    """
    from game_data.constants import PROVISIONAL_NAMES, item_names

    log = tab.capture_log
    line = ("[LIVE] Upgraded Set Slot IV +3. "
            "Highest Potential: 21-80 Fast, 15-38 Bulk")
    single = "[LIVE] Upgraded Set Slot I +5. Highest GS: 82 Fast, 31 Bulk"
    deleted = "[LIVE] Deleted Set Slot VI +0"
    created = "[LIVE] Created Set Slot III +0"
    # An id nothing names, and a name that may not last, on one line.
    named = item_names()
    watched = sorted(name for name in
                     (named.get(rid) for rid in PROVISIONAL_NAMES) if name)
    received = "[LIVE] Received %s +16, 9999999 +1" % (
        watched[0] if watched else "Premium Battle Memory")
    for msg in (line, single, deleted, created, received):
        tab.capture_log_msg(msg, "info")

    out = []
    missing = sorted(rid for rid in PROVISIONAL_NAMES if not named.get(rid))
    if missing:
        out.append(
            f"{missing!r} is in PROVISIONAL_NAMES but no table names it, so "
            f"the Capture Log has no name to draw red and the warning is "
            f"silently absent. An id belongs in RECORDED_NAMES first.")

    def tag_over(row, needle, text):
        col = text.index(needle)
        names = log.tag_names(f"{row}.{col}")
        return names[-1] if names else None

    for row, text, wanted in (
        (1, line, {"Upgraded": "event_good", "21": "value_floor",
                   "80": "value_good", "38": "value_poor",
                   "Fast": "preset_name"}),
        (2, single, {"Upgraded": "event_good", "82": "value_good",
                     "31": "value_poor", "Bulk": "preset_name"}),
        (3, deleted, {"Deleted": "event_bad"}),
        (4, created, {"Created": "event_new"}),
        (5, received, ({watched[0]: "item_provisional",
                        "9999999": "item_unknown"} if watched
                       else {"9999999": "item_unknown"})),
    ):
        for needle, expected in wanted.items():
            got = tag_over(row, needle, text)
            if got != expected:
                out.append(
                    f"in {text!r}, {needle!r} is drawn by tag {got!r}, not "
                    f"{expected!r}. A value tag has to be created AFTER "
                    f"the line tags in `setup_ui`, or the line's own tag "
                    f"outranks it and the whole line goes one colour."
                )
    return out


def _all_none_panels_carry_no_left_padding(built):
    """Why the four All/None panels must keep 0 on their left.

    `border edge -> button` and `border edge -> first non-button
    element` are separate rules with different targets, and inside these
    four panels they answer to separate levers -- `EDGE_PAD` in
    `ui/utils/all_none_row.py` for the buttons, each block's own padx
    for the content. A LabelFrame's `padding` insets every child alike,
    so a non-zero LEFT component there rides both at once and the two
    rules cannot be set independently -- all four `All` buttons follow
    the content off target.

    Returns a list of complaints.
    """
    import tkinter as tk

    wanted = {
        "InventoryTab": ("Slots", "Sets", "Main Stats"),
        "OptimizerTab": ("Exclude Combatant's MFs",),
    }
    out = []
    for attr, titles in wanted.items():
        tab = built.get(attr)
        if tab is None:
            continue

        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)

        by_title = {}
        for w in walk(tab.get_frame()):
            if w.winfo_class() != "TLabelframe":
                continue
            try:
                by_title[str(w.cget("text"))] = w
            except tk.TclError:
                pass
        for title in titles:
            frame = by_title.get(title)
            if frame is None:
                out.append(
                    f"{attr}: no LabelFrame titled {title!r}. The All/None "
                    f"unlink check locates panels by their visible title."
                )
                continue
            padding = frame.cget("padding")
            parts = (padding if isinstance(padding, (tuple, list))
                     else str(padding).split())
            left = int(str(parts[0])) if parts else 0
            if left:
                out.append(
                    f"{title!r} carries a left padding of {left}. That "
                    f"insets its All/None buttons AND its content alike, "
                    f"so `border edge -> button` and `border edge -> "
                    f"first non-button element` stop being separately "
                    f"settable -- put the inset on the block's own padx "
                    f"and leave this at 0."
                )
    return out


def _title_bar_takes_its_colours(root):
    """Windows takes every title bar attribute the app sets.

    DWM answers an attribute id, size or value it does not know with an
    error code rather than an exception, and the caption simply stays
    Windows' default -- nothing else would ever say so. Set on a window
    at alpha 0, which is mapped and so has a frame, but never seen.

    Returns a list of complaints.
    """
    import sys
    import tkinter as tk
    from ui.title_bar import FIRST_DARK_BUILD, style_title_bar
    if sys.platform != "win32":
        return []
    top = tk.Toplevel(root)
    try:
        top.attributes("-alpha", 0.0)
        top.update_idletasks()
        results = style_title_bar(top, "#cdd6f4")
    finally:
        top.destroy()
    build = sys.getwindowsversion().build
    if build >= FIRST_DARK_BUILD and not results:
        return [f"Windows build {build} takes a title bar colour, and "
                f"`style_title_bar` set nothing."]
    failed = [hex(r & 0xFFFFFFFF) for r in results if r != 0]
    if failed:
        return [f"Windows refused title bar attributes with {failed}: the "
                f"caption stays its default colour and nothing says so. "
                f"Check the attribute ids and sizes in `ui/title_bar.py`."]
    return []


def _every_popup_closes_on_escape():
    """Every window the app opens over the main one answers to Escape.

    A window with no Escape is only noticed by someone who presses it,
    and pressing it is the first thing anyone tries on a dialog. The
    `messagebox` ones get it from Windows; the three this app builds
    itself have to ask.

    Scoped to the CLASS or module holding the `Toplevel`, not to the
    function: the tooltip wires the key where the focus is rather than
    on the popup -- a window with `wm_overrideredirect` set never
    receives a keystroke -- so the call sits in a different method of
    the same class.

    Returns a list of complaints.
    """
    out = []
    for path in sorted((SOURCE_ROOT / "ui").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        # Innermost class (else the module) for each node, so a
        # Toplevel can be checked against the scope that would hold the
        # binding.
        scope_of = {}
        for scope in [tree] + [n for n in ast.walk(tree)
                               if isinstance(n, ast.ClassDef)]:
            for node in ast.walk(scope):
                scope_of[node] = scope
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "Toplevel"):
                continue
            scope = scope_of.get(node, tree)
            wired = any(
                (isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                 and c.func.id == "close_on_escape")
                or (isinstance(c, ast.Constant) and c.value == "<Escape>")
                for c in ast.walk(scope))
            if not wired:
                out.append(
                    f"{path.name} line {node.lineno} opens a Toplevel that "
                    f"nothing closes on Escape. Call `close_on_escape` on "
                    f"it -- or, for a window that takes no keyboard focus, "
                    f"bind the key where the focus is."
                )
    return out


def _breakdown_text_stays_ascii():
    """The Stat Contributions block must hold no character Consolas lacks.

    The popup is set in Consolas and sized from it. A character that
    face has no glyph for is drawn from another at another width -- a
    check mark and a cross measured 13px against a 7px cell -- so the
    line is wider than the field reserved for it and is clipped, with
    nothing reporting it. The width is measured rather than counted for
    that reason, but the marks were also unreadable at that size, so
    the text is plain ASCII and this is what keeps it so.

    Reads the string CONSTANTS in `views/optimizer.py`'s
    `breakdown_text`. The values interpolated into them are numbers and
    combatant names, which the game supplies.

    Returns a list of complaints.
    """
    tree = ast.parse((SOURCE_ROOT / "views" / "optimizer.py")
                     .read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.FunctionDef)
                and node.name == "breakdown_text"):
            continue
        for const in ast.walk(node):
            if (isinstance(const, ast.Constant)
                    and isinstance(const.value, str)
                    and not const.value.isascii()):
                stray = [c for c in const.value if not c.isascii()]
                out.append(
                    f"views/optimizer.py breakdown_text line {const.lineno} holds "
                    f"{stray!r}, which Consolas may have no glyph for. The "
                    f"popup sizes itself from that face, so a character "
                    f"drawn from another one is a line wider than the field "
                    f"reserved for it."
                )
        return out
    return ["views/optimizer.py has no breakdown_text to check"]


def _hero_columns_line_up(tab):
    """The combatant list's three column tuples, and its sort map.

    `zip` pairs ids with titles and widths and STOPS at the shortest,
    so a column added to one tuple and not the others is dropped in
    silence -- the tree still builds, with one fewer column than it has
    values to put in.

    A sort key missing from the map is the same shape of failure: the
    lookup falls back to sorting by name, and a heading click then does
    nothing that looks like nothing.

    And every row's values have to be as long as the id tuple, or the
    cells shift left of the headings from the gap onward.

    Returns a list of complaints.
    """
    from ui.tabs.heroes_tab import HERO_COL_PX
    from views.heroes import HERO_COL_IDS, HERO_COL_TITLES

    out = []
    lengths = {"ids": len(HERO_COL_IDS), "titles": len(HERO_COL_TITLES),
               "widths": len(HERO_COL_PX)}
    if len(set(lengths.values())) != 1:
        out.append(
            f"the combatant list's column tuples are {lengths}. They are "
            f"zipped together, so the extra entries are dropped without a "
            f"word."
        )

    tree = getattr(tab, "hero_tree", None)
    if tree is not None:
        if tuple(str(c) for c in tree["columns"]) != tuple(HERO_COL_IDS):
            out.append(
                f"the tree carries columns {tree['columns']}, not "
                f"{HERO_COL_IDS}"
            )
        rows = tree.get_children()
        if rows:
            values = tree.item(rows[0])["values"]
            if len(values) != len(HERO_COL_IDS):
                out.append(
                    f"a row carries {len(values)} values for "
                    f"{len(HERO_COL_IDS)} columns. Every cell after the "
                    f"missing one sits under the wrong heading."
                )

    # The sort map is built inside refresh_heroes, so it is read here
    # off the source rather than off an object.
    source = (SOURCE_ROOT / "ui" / "tabs" / "heroes_tab.py").read_text(
        encoding="utf-8")
    block = source.split("sort_key_map = {", 1)
    if len(block) == 2:
        mapped = set(re.findall(r'"([a-z_]+)":\s*lambda',
                                block[1].split("}", 1)[0]))
        for col in HERO_COL_IDS:
            if col not in mapped:
                out.append(
                    f"column {col!r} has no entry in sort_key_map, so "
                    f"clicking its heading sorts by name instead -- which "
                    f"looks like a heading that does not sort."
                )
    return out


def _gear_cells_take_the_stated_width(tab):
    """Every Equipped Memory Fragments cell is `GEAR_CELL_W` wide.

    The width goes on the grid's columns as a `minsize`, and grid counts
    a cell's own `padx` INSIDE its column: the left column's trailing
    pad, the gap between the two, comes off its cell unless the minsize
    carries it, and the left cells come out that much narrower than the
    right with nothing to say so. Mapped at alpha 0 at the default
    window size, like `_order_mode_ranks_the_roster`.

    Returns a list of complaints.
    """
    import time
    import tkinter as tk
    from ui.scaling import px, WINDOW_H, WINDOW_W
    from ui.tabs.heroes_tab import GEAR_CELL_W
    from ui.utils.presettle import _drain
    cells = dict(getattr(tab, "gear_cells", None) or {})
    if not cells:
        return []
    root, notebook = tab.frame.winfo_toplevel(), tab.frame.master
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Combatants")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
        root.deiconify()
        _drain(root, time.monotonic() + 30)
        widths = {slot: cell.winfo_width() for slot, cell in cells.items()}
    finally:
        root.withdraw()
    want = int(px(GEAR_CELL_W))
    off = {slot: w for slot, w in sorted(widths.items()) if w != want}
    if off:
        return [f"gear cells by slot are {off} px wide, not GEAR_CELL_W's "
                f"{want}. A cell's padx is counted inside its grid "
                f"column, so the column's minsize has to carry it "
                f"(`_pin_gear_cells`)."]
    return []


def _optimizer_lists_missing_when_shown(tab):
    """The Optimizer's combatant list takes the Combatants tab's `Show
    missing characters`: off, only combatants the capture knows; on,
    every combatant the game has -- and one not obtained can be picked.

    Returns a list of complaints.
    """
    from game_data import CHARACTERS
    from views.heroes import HERO_SHOW_MISSING_KEY
    sm = getattr(tab.context, "settings_manager", None)
    if sm is None:
        return ["the Optimizer tab was built with no settings manager."]
    owned = set(tab.optimizer.characters) | set(tab.optimizer.character_info)
    every = {c["name"] for c in CHARACTERS.values()
             if isinstance(c, dict) and c.get("name")}
    missing = sorted(every - owned)
    if not missing:
        return []
    out = []
    was, picked = sm.get(HERO_SHOW_MISSING_KEY, False), \
        tab.selected_character.get()
    sm.settings[HERO_SHOW_MISSING_KEY] = False
    try:
        tab.refresh_hero_list()
        off = set(tab.hero_combo["values"])
        sm.settings[HERO_SHOW_MISSING_KEY] = True
        tab.refresh_hero_list()
        on = set(tab.hero_combo["values"])
        if missing[0] in off or missing[0] not in on:
            out.append(f"{missing[0]}, not obtained, is "
                       f"{'listed' if missing[0] in off else 'not listed'} "
                       f"with Show missing characters off and "
                       f"{'listed' if missing[0] in on else 'not listed'} "
                       f"with it on: the list follows the Combatants "
                       f"tab's box.")
        tab.selected_character.set(missing[0])
        try:
            tab.on_hero_select(None)
        except Exception as e:  # noqa: BLE001
            out.append(f"picking {missing[0]}, not obtained, raised "
                       f"{type(e).__name__}: {e}.")
        else:
            out.extend(_a_missing_pick_reads_its_own(tab, missing[0]))
    finally:
        sm.settings[HERO_SHOW_MISSING_KEY] = was
        tab.selected_character.set(picked)
        tab.refresh_hero_list()
    return out


def _exclude_keeps_a_row_when_empty(tab):
    """With nothing captured, the Exclude block keeps one row's room.

    Closed to nothing it put the All/None row straight under the title,
    and the panel read as something other than a list with nobody in it
    yet. The spacing audit's empty states hold the reading that follows
    (`Exclude Combatant's MFs: top edge -> content`); this holds the
    height that makes it, a checkbox's own, with no window.

    Returns a list of complaints.
    """
    optimizer = tab.optimizer
    kept = optimizer.characters, optimizer.character_info
    optimizer.characters, optimizer.character_info = {}, {}
    try:
        tab.refresh_exclude_heroes()
        tab._reflow_exclude_heroes(force=True)
        height = int(tab.exclude_heroes_frame.cget("height"))
        want = tab._exclude_order_box.winfo_reqheight()
    finally:
        optimizer.characters, optimizer.character_info = kept
        tab.refresh_exclude_heroes()
    if height != want:
        return [f"with nothing captured the Exclude block is {height}px "
                f"tall, not one checkbox row ({want}px). See "
                f"`_reflow_exclude_heroes`: it keeps one row's room."]
    return []


def _order_mode_ranks_the_roster(tab):
    """Exclude Combatant's MFs in Order Mode.

    Ticked with nothing arranged, the names stand in alphabetical
    order, whatever is checked. A drag moves a name and saves the
    order. Everyone before the selected combatant is kept from its
    search and struck through, the selected one bold; with none
    selected, no name is marked. Reset Sort Order takes All and None's
    corner, the toggle keeping its x and centred on the button; it asks
    before forgetting an arranged order, and not when there is none to
    lose. Unticked, the checkbuttons and the buttons come back. Mapped
    at alpha 0 for the toggle's place, like `_share_panel_lines_up`.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.scaling import px, WINDOW_H, WINDOW_W
    from ui.tabs import optimizer_tab
    settings = tab.opt_settings
    heroes = list(getattr(tab, "_exclude_heroes", None) or [])
    if settings is None or len(heroes) < 4:
        return []
    saved = (settings.get_exclude_order_mode(), settings.get_exclude_order(),
             tab.selected_character.get(), tab._current_res_id,
             settings.get_excluded_gear_chars())
    rid = lambda name: str(tab._resolve_res_id(name))  # noqa: E731
    root, notebook = tab.frame.winfo_toplevel(), tab.frame.master
    out = []
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Optimizer")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
        root.deiconify()
        # From the checks, whatever the settings copy left ticked: All
        # has no place to read while Order Mode hides it.
        tab.exclude_order_var.set(False)
        tab._toggle_exclude_order()
        root.update_idletasks()
        box_x = tab._exclude_order_box.winfo_rootx()
        all_x = tab._exclude_all_none[0].winfo_rootx()

        # Two checked, by name the second and the last, so an order
        # taken from the checks would not be alphabetical.
        settings.set_excluded_gear_chars([rid(heroes[1]), rid(heroes[-1])])
        settings.set_exclude_order([])
        tab.selected_character.set("")
        tab._current_res_id = None
        tab.exclude_order_var.set(True)
        tab._toggle_exclude_order()
        root.update_idletasks()
        if tab._exclude_order_names != sorted(heroes):
            out.append(f"Order Mode, ticked with nothing arranged, starts "
                       f"{tab._exclude_order_names[:4]}..., not in "
                       f"alphabetical order ({sorted(heroes)[:4]}...).")
        marked = [h for h, w in tab._order_widgets.items()
                  if str(w.cget("font")) in
                  {str(f) for f in tab._exclude_fonts()}]
        if marked:
            out.append(f"with no combatant selected, Order Mode marks "
                       f"{marked[:3]} struck through or bold: every name "
                       f"keeps its element's colour.")
        placed = [h for h, w in tab._order_widgets.items()
                  if w.winfo_manager() == "place"]
        boxes = [h for h, w in tab._exclude_widgets.items()
                 if w.winfo_manager()]
        if sorted(placed) != sorted(heroes) or boxes:
            out.append(f"Order Mode shows {len(placed)} name(s) of "
                       f"{len(heroes)} and leaves {len(boxes)} checkbox(es) "
                       f"on screen: the names replace the checkboxes.")
        # In reading order: row by row, left to right.
        reading = sorted(placed, key=lambda h: (
            int(tab._order_widgets[h].place_info()["y"]),
            int(tab._order_widgets[h].place_info()["x"])))
        if reading != tab._exclude_order_names:
            out.append(f"Order Mode's names read {reading[:4]}... on "
                       f"screen, not in the order "
                       f"({tab._exclude_order_names[:4]}...).")
        reset, toggle = tab._exclude_reset, tab._exclude_order_box
        if (any(b.winfo_manager() for b in tab._exclude_all_none)
                or not reset.winfo_manager()
                or reset.winfo_rootx() != all_x
                or toggle.winfo_rootx() != box_x):
            out.append(f"Order Mode leaves All and None showing, hides "
                       f"Reset Sort Order, puts it at x="
                       f"{reset.winfo_rootx()} rather than All's {all_x}, "
                       f"or moves its toggle from x={box_x} to "
                       f"x={toggle.winfo_rootx()}.")
        middles = [w.winfo_rooty() * 2 + w.winfo_height()
                   for w in (reset, toggle)]
        if abs(middles[0] - middles[1]) > 2:
            out.append(f"Order Mode's toggle is centred {middles[1] / 2} "
                       f"down and Reset Sort Order {middles[0] / 2}: the "
                       f"toggle stays centred on the button.")

        # Dropped on the left half of a row's first name, a name goes
        # before it; on the right half of its last, after it.
        row = tab._exclude_partition[0]
        frame = tab.exclude_heroes_frame
        left, top, width = tab._exclude_places[row[0]]
        before = tab._exclude_drop_at(frame.winfo_rootx() + left + 1,
                                      frame.winfo_rooty() + top + 1)[0]
        left, top, width = tab._exclude_places[row[-1]]
        after = tab._exclude_drop_at(frame.winfo_rootx() + left + width - 1,
                                     frame.winfo_rooty() + top + 1)[0]
        order = tab._exclude_order_names
        if (before, after) != (order.index(row[0]),
                               order.index(row[-1]) + 1):
            out.append(f"a drop on the first name's left half lands at "
                       f"{before} and on the last name's right half at "
                       f"{after}, not before the one and after the other.")

        last = tab._exclude_order_names[-1]
        tab._exclude_move(last, 0)
        if (tab._exclude_order_names[0] != last
                or settings.get_exclude_order()[:1] != [rid(last)]):
            out.append(f"{last}, moved to the front, stands at "
                       f"{tab._exclude_order_names.index(last)} and is "
                       f"saved {settings.get_exclude_order()[:2]}: a move "
                       f"is the order's and is saved.")

        # Reset Sort Order on that arranged order: refused, nothing
        # moves; accepted, the order is forgotten and the names stand
        # alphabetically; pressed again, there is nothing to ask about.
        asked = []
        real_ask = optimizer_tab.messagebox.askyesno
        try:
            arranged = list(tab._exclude_order_names)
            optimizer_tab.messagebox.askyesno = \
                lambda *a, **k: asked.append(a) or False
            tab._reset_exclude_order()
            refused = list(tab._exclude_order_names)
            optimizer_tab.messagebox.askyesno = \
                lambda *a, **k: asked.append(a) or True
            tab._reset_exclude_order()
            accepted = (list(tab._exclude_order_names),
                        settings.get_exclude_order())
            tab._reset_exclude_order()
        finally:
            optimizer_tab.messagebox.askyesno = real_ask
        if (len(asked) != 2 or refused != arranged
                or accepted != (sorted(heroes), [])):
            out.append(f"Reset Sort Order asked {len(asked)} time(s) over "
                       f"a refusal, an acceptance and an already sorted "
                       f"order, and left {refused[:3]}... refused and "
                       f"{accepted[0][:3]}... saved as "
                       f"{accepted[1][:3]} accepted: it asks only when "
                       f"an arranged order would be lost, keeps it on a "
                       f"refusal, and otherwise sorts alphabetically.")

        # The selected combatant where the one just before it, and one
        # more before that, wear MFs: an exclusion cut a place short or
        # long then shows in the search.
        order = list(tab._exclude_order_names)
        wearing = [i for i, h in enumerate(order)
                   if h in tab.optimizer.characters]
        at = next((i + 1 for n, i in enumerate(wearing)
                   if n >= 1 and i + 2 < len(order)), None)
        if at is None:
            return out
        pick = order[at]
        tab.selected_character.set(pick)
        tab._current_res_id = tab._resolve_res_id(pick)
        tab.refresh_exclude_heroes()
        got = sorted(tab._build_optimizer_settings()["excluded_heroes"])
        expected = sorted(h for h in order[:at]
                          if h in tab.optimizer.characters)
        if got != expected:
            out.append(f"with {pick} at {at} in the order, its search "
                       f"excludes {got}, not those before it that wear "
                       f"MFs ({expected}).")
        strike, bold = (str(f) for f in tab._exclude_fonts())
        fonts = [str(tab._order_widgets[h].cget("font"))
                 for h in order[at - 1:at + 2]]
        if (fonts[0], fonts[1]) != (strike, bold) \
                or fonts[2] in (strike, bold):
            out.append(f"Order Mode draws the names around the selected "
                       f"combatant in {fonts}: the one before it struck "
                       f"through, the selected one bold, the next plain.")

        tab.exclude_order_var.set(False)
        tab._toggle_exclude_order()
        root.update_idletasks()
        if (any(w.winfo_manager() for w in tab._order_widgets.values())
                or not all(b.winfo_manager() for b in tab._exclude_all_none)
                or tab._exclude_reset.winfo_manager()
                or tab._exclude_order_box.winfo_rootx() != box_x):
            out.append("unticked, Order Mode leaves its names or Reset "
                       "Sort Order up, All and None hidden, or its toggle "
                       "moved: the checkboxes and the buttons come back "
                       "where they were.")
    finally:
        settings.set_exclude_order_mode(saved[0])
        settings.set_exclude_order(saved[1])
        settings.set_excluded_gear_chars(saved[4])
        tab.exclude_order_var.set(saved[0])
        tab._show_all_none(not saved[0])
        tab.selected_character.set(saved[2])
        tab._current_res_id = saved[3]
        tab.refresh_exclude_heroes()
        root.withdraw()
    return out


def _a_missing_pick_reads_its_own(tab, name):
    """A combatant not obtained, once picked, is filed under its own
    res_id -- so its stored settings, shipped defaults included, fill
    the panel -- and its Potential 7 fill buttons press where the game
    data knows its checks.

    Returns a list of complaints.
    """
    from game_data import CHARACTERS
    from game_data.potential_7 import potential_7_minimums
    want = next(int(rid) for rid, c in CHARACTERS.items()
                if isinstance(c, dict) and c.get("name") == name)
    out = []
    if tab._current_res_id != want:
        out.append(f"{name}, not obtained, is filed under res_id "
                   f"{tab._current_res_id!r}, not {want}: its own settings "
                   f"and shipped defaults never reach the panel, which "
                   f"shows a blank entry instead.")
    pressable = bool(potential_7_minimums(want))
    states = {str(b.cget("state")) for b in tab.p7_buttons.values()}
    if states != {"normal" if pressable else "disabled"}:
        out.append(f"{name}'s Potential 7 fill buttons are {sorted(states)} "
                   f"where the game data "
                   f"{'knows' if pressable else 'does not know'} its "
                   f"checks.")
    return out


def _p7_fill_says_auto_where_priced(tab):
    """A combatant whose Potential 7 the score prices in full gets
    ` Auto` on the fill caption and struck-through buttons that still
    press; one with an unpriced Potential 7 gets neither.

    Returns a list of complaints.
    """
    from game_data import CHARACTERS
    from game_data.potential_7 import (POTENTIAL_7, potential_7_minimums,
                                       priced_in_full)
    from ui.tabs import optimizer_tab as mod

    def named(want_priced):
        for res_id in POTENTIAL_7:
            name = (CHARACTERS.get(res_id) or {}).get("name")
            if (name and priced_in_full(res_id) == want_priced
                    and potential_7_minimums(res_id)
                    and tab._resolve_res_id(name) == res_id):
                return name
        return None

    out = []
    try:
        for priced in (True, False):
            name = named(priced)
            if name is None:
                out.append(f"no combatant with a "
                           f"{'priced' if priced else 'unpriced'} Potential "
                           f"7 check to try the fill caption on.")
                continue
            tab._update_p7_fill_buttons(name)
            caption = tab.p7_caption.cget("text")
            styles = {str(b.cget("style")) or "TButton"
                      for b in tab.p7_buttons.values()}
            states = {str(b.cget("state")) for b in tab.p7_buttons.values()}
            want = (mod.P7_FILL_CAPTION
                    + (mod.P7_AUTO_SUFFIX if priced else ""))
            want_style = mod.P7_AUTO_STYLE if priced else "TButton"
            if caption != want or styles != {want_style} \
                    or states != {"normal"}:
                out.append(
                    f"for {name} ({'priced' if priced else 'unpriced'}) "
                    f"the fill caption reads {caption!r}, the buttons are "
                    f"styled {styles} and {states} -- not {want!r}, "
                    f"{want_style} and normal. Struck-through buttons "
                    f"still press: a minimum stays the user's to set.")
    finally:
        tab._update_p7_fill_buttons(tab.selected_character.get())
    return out


def _own_fragments_read_green(tab):
    """In Selected Build, a fragment the selected combatant wears takes
    the green tag in place of its rarity's, and every other row keeps
    its rarity's. Read off the loaded snapshot: a build mixing one
    combatant's gear with another's.

    Returns a list of complaints.
    """
    from ui.tabs import optimizer_tab as mod
    worn = {}
    for frag in getattr(tab.optimizer, "fragments", ()) or ():
        if frag.equipped_to:
            worn.setdefault(frag.equipped_to, []).append(frag)
    owners = [name for name, frags in worn.items() if frags]
    if len(owners) < 2:
        return []
    mine, theirs = owners[0], owners[1]
    gear = worn[mine][:3] + worn[theirs][:3]
    was = tab.selected_character.get()
    out = []
    try:
        tab.selected_character.set(mine)
        tab._populate_detail(gear)
        for iid in tab.detail_tree.get_children():
            owner = tab.detail_tree.set(iid, "owner")
            tags = tuple(tab.detail_tree.item(iid, "tags"))
            if (mod.OWN_FRAGMENT_TAG in tags) != (owner == mine) \
                    or len(tags) != 1:
                out.append(
                    f"a Selected Build row owned by {owner!r}, with "
                    f"{mine!r} selected, is tagged {tags}. The selected "
                    f"combatant's own fragments take "
                    f"{mod.OWN_FRAGMENT_TAG!r} alone, everyone else's "
                    f"their rarity alone.")
                break
    finally:
        tab.selected_character.set(was)
        tab.detail_tree.delete(*tab.detail_tree.get_children())
    return out


def _conditional_rows_swap(tab):
    """A Stats Comparison row a conditional set moves swaps between its
    values without and with the effect, marked while the effect is in;
    every other row holds still; and with nothing to swap no timer
    runs.

    Returns a list of complaints.
    """
    from views.optimizer import COND_MARK
    plain = {"ATK": 1000, "CRate": 20.0, "CDmg": 150.0}
    cond = dict(plain, CDmg=162.0)
    out = []
    tab.is_hidden = lambda: False
    try:
        tab._populate_stats_compare(plain, plain, cond, cond)
        rows = {tab.stats_tree.set(iid, "stat"): iid
                for iid in tab.stats_tree.get_children()}
        swapping = sorted(tab.stats_tree.set(iid, "stat")
                          for iid in tab._cond_rows)
        if swapping != ["CDMG%"] or tab._cond_after is None:
            out.append(f"with only CDMG% moved by a conditional set, rows "
                       f"{swapping} swap and the timer is "
                       f"{'not ' if tab._cond_after is None else ''}"
                       f"running.")
            return out
        tab._cond_swap_step()
        crit = tab.stats_tree.item(rows["CDMG%"], "values")
        atk = tab.stats_tree.item(rows["ATK"], "values")
        if crit[0] != "CDMG%" + COND_MARK or crit[1] != "162.0" \
                or atk[0] != "ATK":
            out.append(f"one swap shows CDMG% as {crit} and ATK as {atk}: "
                       f"the moved row takes its with-the-effect values "
                       f"and the mark, the rest hold still.")
        tab._cond_swap_step()
        if tab.stats_tree.item(rows["CDMG%"], "values")[0] != "CDMG%":
            out.append("a second swap leaves CDMG% marked: the swap goes "
                       "back and forth, not one way.")
        tab._populate_stats_compare(plain, None, plain, None)
        if tab._cond_rows or tab._cond_after is not None:
            out.append("with nothing conditional the swap keeps rows or "
                       "a timer.")
    finally:
        del tab.is_hidden
        tab._cond_swap_stop(paint=False)
        tab._cond_rows = {}
        tab.stats_tree.delete(*tab.stats_tree.get_children())
    return out


def _level_stepper_offers_auto(tab):
    """AUTO must be reachable, storable, and safe from the level sync.

    `Auto` stores as None, which the optimizer already reads as "take
    the combatant's own level". Three things can quietly take it away
    and none of them raises:

    * a stepper built from `from_`/`to` again, which has no room for a
      word and so drops the stop entirely;
    * the generic clamp, which reads `from`/`to` off the widget -- both
      0 on a `values` spinbox -- and would snap every level to zero;
    * `_sync_optimize_level`, which writes the observed level into the
      entry. Running that over an Auto entry turns the default into a
      choice nobody made, on the first load, for every combatant.

    Returns a list of complaints.
    """
    from ui.tabs.optimizer_tab import LEVEL_AUTO, LEVEL_CHOICES
    from optimizer_settings_manager import _fresh_character_settings

    out = []

    def walk(w):
        yield w
        for c in w.winfo_children():
            yield from walk(c)

    name = str(tab.optimize_for_level_var)
    spin = next((w for w in walk(tab.get_frame())
                 if w.winfo_class() == "Spinbox"
                 and str(w.cget("textvariable")) == name), None)
    if spin is None:
        return ["no Spinbox bound to the Optimize for LVL variable"]

    values = tuple(str(v) for v in spin.cget("values"))
    if values != tuple(LEVEL_CHOICES):
        out.append(
            f"the level stepper offers {values}, not {tuple(LEVEL_CHOICES)}. "
            f"AUTO has to be one of its stops: it is not a number, so a "
            f"stepper bounded by from_/to cannot reach it at all.")
    elif str(spin.cget("wrap")) not in ("0", "false", "False"):
        out.append(
            "the level stepper wraps, so stepping below 60 comes back "
            "round at 62 instead of stopping on Auto.")
    else:
        tab.optimize_for_level_var.set(LEVEL_CHOICES[1])
        spin.invoke("buttondown")
        if tab.optimize_for_level_var.get() != LEVEL_AUTO:
            out.append(
                f"stepping one below {LEVEL_CHOICES[1]} reached "
                f"{tab.optimize_for_level_var.get()!r} rather than "
                f"{LEVEL_AUTO!r}, which is the only way into Auto from the "
                f"buttons -- there is no level under 60 to type.")

    # The clamp, called rather than typed: Tk delivers no key event to
    # an unmapped widget.
    for typed, want in (("55", LEVEL_AUTO), ("99", LEVEL_CHOICES[-1]),
                        ("nonsense", LEVEL_CHOICES[2])):
        tab.optimize_for_level_var.set(LEVEL_CHOICES[2])
        tab._commit_level_clamp()
        tab.optimize_for_level_var.set(typed)
        tab._commit_level_clamp()
        got = tab.optimize_for_level_var.get()
        if got != want:
            out.append(
                f"typing {typed!r} into the level stepper left {got!r}, "
                f"not {want!r}. `values` bounds the buttons and the wheel "
                f"only -- typed text reaches the variable unchecked, and "
                f"the optimizer then reads a level nobody offered.")

    if _fresh_character_settings("probe")["optimize_for_level"] is not None:
        out.append(
            "a fresh character entry carries a LEVEL rather than None, so "
            "Auto is not the default it is meant to be.")

    # The sync, over an entry on Auto.
    if tab.opt_settings is not None:
        probe_rid, probe_name = "999999", "_probe_combatant_"
        characters = tab.opt_settings.data.setdefault("characters", {})
        kept_entry = characters.get(probe_rid)
        kept_info = tab.optimizer.character_info.get(probe_name)
        seen = tab.opt_settings.data.setdefault("optimize_level_seen", {})
        kept_seen = seen.get(probe_rid)
        try:
            characters[probe_rid] = _fresh_character_settings(probe_name)
            tab.optimizer.character_info[probe_name] = type(
                "_Info", (), {"level": 62})()
            seen.pop(probe_rid, None)
            tab._sync_optimize_level(probe_rid, probe_name)
            after = characters[probe_rid]["optimize_for_level"]
            if after is not None:
                out.append(
                    f"the level sync wrote {after!r} over an entry on Auto. "
                    f"Following the combatant's level is what Auto already "
                    f"does, and the entry is the DEFAULT -- so this fires "
                    f"on the first load for every new combatant and no "
                    f"stepper ever reads Auto again.")
        finally:
            if kept_entry is None:
                characters.pop(probe_rid, None)
            else:
                characters[probe_rid] = kept_entry
            if kept_info is None:
                tab.optimizer.character_info.pop(probe_name, None)
            else:
                tab.optimizer.character_info[probe_name] = kept_info
            if kept_seen is None:
                seen.pop(probe_rid, None)
            else:
                seen[probe_rid] = kept_seen
    return out


def _checklist_redraw_replaces_nothing(tab):
    """A Checklist refresh that changes nothing must rebuild nothing.

    The tab redraws whenever a capture saves, which during a login
    burst is many times a minute, and whenever the tab is shown. If
    that rewrites the columns, every embedded checkbox is destroyed and
    recreated and the Text reflows -- the whole tab blinks, once per
    save, for no change at all.

    Widget IDENTITY is what says so: same data in, same widgets out.
    Comparing the drawn text would pass happily while every widget
    behind it was replaced.

    Returns a list of complaints.
    """
    def widgets(w, out):
        out.append(w)
        for child in w.winfo_children():
            widgets(child, out)
        return out

    frame = tab.get_frame()
    before = widgets(frame, [])
    boxes = sum(len(v) for v in tab._boxes.values())
    tab.refresh_checklist()
    after = widgets(frame, [])
    if len(before) != len(after) or any(a is not b for a, b in
                                        zip(before, after, strict=True)):
        return [
            f"refreshing the Checklist with unchanged data replaced its "
            f"widgets ({len(before)} before, {len(after)} after, "
            f"{boxes} checkbox(es) in the columns). Every capture save "
            f"triggers this refresh, so the tab blinks each time."
        ]

    # And a changed READING must patch, not rebuild. A countdown moves
    # every time the tab is looked at, so this is the common case, not
    # the rare one.
    #
    # **The column has to be one holding checkboxes.** Only an embedded
    # window is destroyed by a rewrite, so a column of plain rows shows
    # the same widgets either way and would pass without testing
    # anything. With no captured snapshot there are no shop rows at
    # all, and there is nothing here to check.
    with_boxes = [t for t, boxes in tab._boxes.items() if boxes]
    if not with_boxes:
        return []
    title = with_boxes[0]
    text, rows = tab.column_texts[title]
    keyed = [key for key, _label, widest in rows if widest]
    if not keyed:
        return []
    from views import checklist as mod
    moved = mod._readings(getattr(tab.optimizer, "raw_data", None) or {})
    moved[keyed[0]] = [("999999", mod.TODO)]
    tab._fill(title, text, rows, moved)
    patched = widgets(frame, [])
    if len(after) != len(patched) or any(a is not b for a, b in
                                         zip(after, patched, strict=True)):
        return [
            f"changing one reading in the {title} column replaced its "
            f"widgets ({len(after)} before, {len(patched)} after). A row's "
            f"value is its own stretch of the line and can be rewritten "
            f"on its own; rebuilding the block destroys every checkbox in "
            f"it and the reflow shows."
        ]
    if "999999" not in text.get("1.0", "end"):
        return [f"patching the {title} column's first reading did not put "
                f"the new value on screen."]

    # Ticking a box rebuilds ONE column. It has to rebuild that one --
    # an untracked product sinks within its shop, so the rows move --
    # but the other three hold nothing that changed.
    #
    # `_tracked` is swapped rather than the manager written to: the
    # manager saves to `settings/`, which is the maintainer's.
    others = {t: widgets(tab.column_texts[t][0], [])
              for t in tab.column_texts if t != title}
    # **The LAST product of a shop**, which is the case that once got
    # through: untracking it changes its colour and moves no row, so a
    # redraw decided on the row keys alone found them unchanged, left
    # the column standing, and rewrote the Text that was on screen.
    shop_keys = [key for key, _l, _w in rows if mod._is_shop(key)]
    # A row can stand for SEVERAL products -- see `shop_display_rows`
    # -- and it reads as tracked while any of them does, so the whole
    # group has to flip for the row to change at all.
    products = set(mod._products_of(shop_keys[-1]))
    original = tab._tracked
    tab._tracked = lambda p, _f=original, _ps=products: (
        not _f(p) if p in _ps else _f(p))

    # A rebuilt column must be FILLED BEFORE IT IS SHOWN. Tk destroys
    # an embedded window with its text, so a rebuild always builds new
    # checkboxes, and one built inside a Text that is already on screen
    # appears at the Text's origin until `window_create` places it -- a
    # white dot at the top left of the column, once per box.
    #
    # `winfo_manager()` is what says so headlessly: empty means no
    # geometry manager has the widget, so neither it nor anything
    # inside it can be mapped. `winfo_ismapped` would read False for
    # every widget here, the test root never being shown.
    managers = []
    fill = tab._fill
    tab._fill = lambda t, txt, r, rd, _f=fill: (
        managers.append((t, txt.winfo_manager())), _f(t, txt, r, rd))[1]
    try:
        tab.refresh_checklist()
    finally:
        tab._tracked = original
        tab._fill = fill
    # The FIRST fill of that column is the one that populated it; the
    # refresh's own pass over every column comes after and finds
    # nothing to do, on a Text that is by then rightly packed.
    first = next((manager for t, manager in managers if t == title), None)
    if first:
        return [
            f"the {title} column was filled while its Text was already "
            f"managed by {first!r}. Build the replacement unmanaged, "
            f"fill it, drop the old one and only then pack it -- "
            f"otherwise every checkbox flashes at the column's origin "
            f"before it lands."
        ]
    for other, before_widgets in others.items():
        now = widgets(tab.column_texts[other][0], [])
        if len(before_widgets) != len(now) or any(
                a is not b for a, b in zip(before_widgets, now, strict=True)):
            return [
                f"ticking a product in the {title} column rebuilt the "
                f"{other} column too. Every column redrawing for a change "
                f"in one is what makes the whole tab blink on a click."
            ]
    tab.refresh_checklist()
    return []


def _log_presets_redraw_replaces_nothing(tab):
    """A Log Presets refresh with unchanged assignments rebuilds nothing.

    It runs on every snapshot load, and a login burst saves several
    times in a few seconds -- so an unconditional rebuild destroys and
    recreates every checkbox two or three times while the user watches.
    That shows as a dot blinking in the corner of the first one.

    Widget IDENTITY is what says so: same assignments in, same widgets
    out. Comparing the labels would pass while every widget behind them
    was replaced.

    Returns a list of complaints.
    """
    def widgets(w, out):
        out.append(w)
        for child in w.winfo_children():
            widgets(child, out)
        return out

    frame = getattr(tab, "log_presets_list_frame", None)
    if frame is None:
        return []
    before = widgets(frame, [])
    tab.refresh_log_presets()
    after = widgets(frame, [])
    if len(before) != len(after) or any(a is not b for a, b in
                                        zip(before, after, strict=True)):
        return [
            f"refreshing Log Presets with unchanged assignments replaced "
            f"its widgets ({len(before)} before, {len(after)} after). "
            f"Every capture save triggers this refresh, so the checklist "
            f"blinks each time."
        ]
    return []


def _log_presets_keep_through_a_new_width(tab):
    """A new width that needs no new column count rebuilds nothing.

    The panel is 1px wide until the Capture tab is first shown, so a
    signature holding the raw width sees it change on the first visit
    and rebuilds every checkbox in view on the second -- for a column
    count that has not moved. The count is what decides.

    Returns a list of complaints.
    """
    from ui.tabs.capture_tab import _log_preset_grid_width

    frame = getattr(tab, "log_presets_list_frame", None)
    shown = getattr(tab, "_log_preset_columns_shown", None)
    if frame is None or not tab._log_preset_vars or not shown:
        return []
    widths = [w.winfo_reqwidth() for w in frame.winfo_children()]
    width = _log_preset_grid_width(widths, shown) + 1
    # The width the frame reports, and nothing else: an instance
    # attribute over the method, taken off again below.
    frame.winfo_width = lambda: width
    try:
        if tab._log_preset_columns(frame, widths) != shown:
            return []           # no width holds this count: nothing to ask
        before = list(frame.winfo_children())
        tab.refresh_log_presets()
        after = list(frame.winfo_children())
    finally:
        del frame.winfo_width
    if len(before) != len(after) or any(a is not b for a, b in
                                        zip(before, after, strict=True)):
        return [
            f"Log Presets rebuilt its checkboxes when the panel's width "
            f"changed and its column count ({shown}) did not. The panel "
            f"first gets its width when the Capture tab is shown, so "
            f"this rebuilds the list in view on the second visit. See "
            f"`CaptureTab.refresh_log_presets`."
        ]
    return []


def _set_filters_redraw_replaces_nothing(tab):
    """The Memory Fragments filters rebuild only when their words change.

    Both load paths call `populate_set_filters`, and the live one runs
    on every snapshot save -- a login burst is several in a few
    seconds. Each call destroyed every set checkbox and its count, and
    the unknown-mains row with them, so the panel blinked while the
    user watched.

    **What a cell shows is what decides it**: the set names in the
    order they are laid out, each with the number owned beside it. The
    count also sets its column's width, and the column COUNT is fixed,
    so nothing else about the layout can move while those hold still.

    Widget IDENTITY is what the case reads. Comparing the labels would
    pass while every widget behind them was replaced.

    Returns a list of complaints.
    """
    def widgets(w, out):
        out.append(w)
        for child in w.winfo_children():
            widgets(child, out)
        return out

    out = []
    frame = getattr(tab, "inv_set_frame_inner", None)
    if frame is not None:
        before = widgets(frame, [])
        tab.populate_set_filters()
        after = widgets(frame, [])
        if len(before) != len(after) or any(a is not b for a, b in
                                            zip(before, after, strict=True)):
            out.append(
                f"reloading with the same fragments replaced the Sets "
                f"filters ({len(before)} widgets before, {len(after)} "
                f"after). Every capture save calls this, so the panel "
                f"blinks each time.")

    # **The unknown-mains row needs an unknown main to be about.** No
    # snapshot is guaranteed to hold one, and a row of no widgets is
    # rebuilt indistinguishably from one that is left alone -- so the
    # case makes one rather than hoping for it.
    unknown = getattr(tab, "inv_main_unknown_frame", None)
    held = list(getattr(tab.optimizer, "fragments", []) or [])
    if unknown is not None and held:
        odd = SimpleNamespace(
            set_name=held[0].set_name,
            main_stat=SimpleNamespace(name="Nothing Names This%"))
        tab.optimizer.fragments = held + [odd]
        try:
            tab.populate_set_filters()
            before = widgets(unknown, [])
            tab.populate_set_filters()
            after = widgets(unknown, [])
        finally:
            tab.optimizer.fragments = held
        if len(before) < 2:
            out.append(
                f"a fragment with a main nothing names left the unknown "
                f"row holding {len(before)} widget(s). The case cannot "
                f"say anything about a row that was never built.")
        elif len(before) != len(after) or any(a is not b for a, b in
                                              zip(before, after, strict=True)):
            out.append(
                f"reloading with the same fragments replaced the unknown "
                f"mains row ({len(before)} widgets before, {len(after)} "
                f"after). It is rebuilt from the same two load paths, so "
                f"it blinks on every capture save with the rest.")

    # And a CHANGE still rebuilds. A gate that never opens is a panel
    # that stops telling the truth about what is owned -- the counts in
    # the labels are read off the fragments.
    frame = getattr(tab, "inv_set_frame_inner", None)
    held = list(getattr(tab.optimizer, "fragments", []) or [])
    if frame is not None and held:
        before = widgets(frame, [])
        tab.optimizer.fragments = held[1:]
        try:
            tab.populate_set_filters()
        finally:
            tab.optimizer.fragments = held
        after = widgets(frame, [])
        if len(before) == len(after) and all(a is b for a, b in
                                             zip(before, after, strict=True)):
            out.append(
                "dropping a fragment rebuilt nothing. The bracketed count "
                "beside each set name is read off the fragments, so a gate "
                "that holds through a change leaves the panel stating a "
                "number that is no longer true.")
        tab.populate_set_filters()
    return out


def _countdowns_line_up(tab):
    """Deadlines sit in a column, and the Events block has its own.

    A countdown placed after its row's reading starts wherever that
    reading ends: five rows, five places. Each is written to a TAB
    STOP -- one for the rows above the shops and
    one for the Events block below them, each measured against its own
    members, so a long reading in one does not push the other's
    deadlines across.

    **Read off the STOPS and the tab count, not off pixels.** The
    column is not mapped here, so nothing has an x; what can be read
    is that the line ends with a tab before its countdown and that the
    tag it carries declares a stop for it.

    Returns a list of complaints.
    """
    import tkinter as tk
    from views.checklist import (
        COLUMN_SEP,
        COUNTDOWN_EVENTS,
        COUNTDOWN_FIXED,
        COUNTDOWN_STOP_PREFIX,
        COUNTDOWN_LEFT,
        EVENT_KEY_PREFIX,
        LINE_SEP,
    )
    import re
    out = []
    held = tab.column_texts.get("Other")
    if held is None:
        return ["the Other column built no Text to read."]
    text, _rows = held

    # **A stop tag exists only once a row needs it**, and `tag_cget`
    # raises on one that was never configured rather than answering
    # empty. The rows above the shops are the fixed schedule and are
    # always drawn; the Events block is only there while the account
    # has events, so its stop is demanded only when its rows are.
    declared = set(text.tag_names())
    stops = {}
    for group in (COUNTDOWN_FIXED, COUNTDOWN_EVENTS):
        name = COUNTDOWN_STOP_PREFIX + group
        raw = text.tag_cget(name, "tabs") if name in declared else ()
        stops[group] = [int(float(x)) for x in
                        (raw.split() if isinstance(raw, str) else raw)]
    events = any(str(row[0][0]).startswith(EVENT_KEY_PREFIX)
                 for row in tab._rendered.get("Other") or ())
    if (len(stops[COUNTDOWN_FIXED]) < 2
            or (events and len(stops[COUNTDOWN_EVENTS]) < 3)):
        return [
            f"the two deadline columns declare {stops!r}. The rows above "
            f"the shops need a stop for their countdown; the Events block "
            f"needs that and one more for the `Finished?` box at the end "
            f"of a row."]
    if events and stops[COUNTDOWN_FIXED][1] == stops[COUNTDOWN_EVENTS][1]:
        out.append(
            f"both deadline columns landed on {stops[COUNTDOWN_FIXED][1]}. "
            f"They are measured against different rows and only agree by "
            f"accident -- if this is ever a real coincidence, widen one of "
            f"the reserves rather than deleting the case.")

    # Every row that shows a countdown reaches it through a tab.
    for number, line in enumerate(
            text.get("1.0", tk.END).split(LINE_SEP), 1):
        found = re.search(r"\d+[dhm]" + re.escape(COUNTDOWN_LEFT), line)
        if not found:
            continue
        tags = text.tag_names("%d.0" % number)
        if not any(str(t).startswith(COUNTDOWN_STOP_PREFIX) for t in tags):
            continue                      # a shop heading, at its own stop
        at = found.start()
        if not line[:at].endswith(COLUMN_SEP):
            out.append(
                f"a deadline is written as {line[:at][-12:]!r} + the "
                f"countdown, without a tab before it -- so it starts "
                f"wherever the reading beside it happens to end.")
            break
    return out


def _finished_boxes_ask_only_where_it_is_open(tab):
    """The `Finished?` box appears on exactly the rows it is a question for.

    A row the game has called finished is not asked about, and neither
    is one with work left to do. What is left is a tally at its own
    ceiling that nothing proves -- the one state a person looking at
    the game can settle and this program cannot.

    **Counted against the READINGS, never against the tab's own list
    of open questions.** That list is what draws the boxes, so
    comparing the two would agree however wrong both were.

    Returns a list of complaints.
    """
    import schedules
    from views.checklist import (
        EVENT_KEY_PREFIX,
        FINISHED_LABEL,
        NOT_ASKED_GROUPS,
        unsure_ceiling,
    )
    out = []
    drawn = tab._rendered.get("Other")
    if drawn is None:
        return ["the Other column rendered nothing to read."]
    manager = getattr(tab.context, "checklist_manager", None)
    held = schedules.groups(getattr(tab.optimizer, "raw_data", None))
    never = {str(name) for group in NOT_ASKED_GROUPS
             for name in held.get(group) or ()}
    want, carry = set(), set()
    for (key, _label, _tracked, segments, box), *_rest in drawn:
        if not str(key).startswith(EVENT_KEY_PREFIX):
            continue
        if box is not None:
            carry.add(key)
        name = key[len(EVENT_KEY_PREFIX):]
        answered = bool(manager is not None and name in manager.finished)
        if name not in never and (unsure_ceiling(segments) is not None
                                  or answered):
            want.add(key)
    if carry != want:
        out.append(
            f"the Events block draws `Finished?` on {sorted(carry)!r} where "
            f"the readings leave the question open on {sorted(want)!r}. The "
            f"box is the only way to answer one, and drawing it where the "
            f"GAME has already answered invites a user to contradict it.")

    boxes = [b for b in tab._boxes.get("Other", [])
             if str(b.cget("text")) == FINISHED_LABEL]
    if len(boxes) != len(carry):
        out.append(
            f"{len(carry)} row(s) carry the question and {len(boxes)} "
            f"checkbox(es) were built. A box the column forgot to keep is "
            f"a widget nothing destroys on the next rewrite.")
    shades = {str(b.cget("fg")) for b in boxes}
    if len(shades) > 1 and not any(
            row[0][4] and row[0][4][2] for row in drawn):
        out.append(
            f"the boxes are drawn in {sorted(shades)!r} with none of them "
            f"answered. Unanswered is yellow and answered is orange; two "
            f"unanswered ones cannot differ.")
    return out


def _a_shut_seasonal_shop_keeps_its_width(tab):
    """The Galactic Disaster column is as wide shut as with its shelves.

    Between seasons it draws one line where the shop stood, and a
    column sized to that line leaves the five columns' spare width to
    grow every gap -- the whole tab shifting at the season's end and
    back when the next shop opens. `COLUMN_RESERVE` hands the shut
    column the newest listed season's shelves to be measured by.

    Built both ways off the snapshot's own shelves, not shown.

    Returns a list of complaints.
    """
    import tkinter as tk
    from tkinter import ttk
    from views import checklist as mod

    raw = getattr(tab.optimizer, "raw_data", None) or {}
    shelf = mod._shelf_season(raw)
    if not shelf:
        note("no seasonal shelves on the wire, so a shut shop's width "
             "was not checked")
        return []
    shop = (mod.SEASONAL_SHOP_CATEGORY, mod.shop_stock.ALL_SCREENS)
    period = mod.PERIOD_BY_COLUMN[mod.SEASONAL_COLUMN]
    head = mod.shop_head_key(shop, period)
    drawn = ((head, mod.shop_stock.SHOPS[shop], None),) + mod.shop_rows(
        shop, period, raw, shelf)
    waiting = ((mod.NEXT_DISASTER_ROW, mod.DISASTER_NEXT % "20 days",
                None),)

    def width(rows, reserve):
        mod.SHOP_TOTAL_RESERVE[head] = mod.shop_total_widest(
            shop, period, raw, shelf)
        mod.COLUMN_RESERVE[mod.SEASONAL_COLUMN] = reserve
        parent = ttk.Frame(tab.frame)
        try:
            tab._build_column(parent, mod.SEASONAL_COLUMN, rows)
            holders = [child for child in parent.winfo_children()
                       if isinstance(child, tk.Frame)
                       and any(isinstance(inner, tk.Text)
                               for inner in child.winfo_children())]
            return int(holders[0].cget("width")) if holders else None
        finally:
            parent.destroy()

    # The builder files its Text and heading label on the tab by title;
    # the tab's own must survive two builds into frames destroyed here.
    was = mod.COLUMN_RESERVE.get(mod.SEASONAL_COLUMN, ())
    label = tab._period_labels.get(mod.SEASONAL_COLUMN)
    text = tab.column_texts.get(mod.SEASONAL_COLUMN)
    try:
        open_wide = width(drawn, ())
        shut_wide = width(waiting, drawn)
    finally:
        mod.COLUMN_RESERVE[mod.SEASONAL_COLUMN] = was
        for held, value in ((tab._period_labels, label),
                            (tab.column_texts, text)):
            if value is None:
                held.pop(mod.SEASONAL_COLUMN, None)
            else:
                held[mod.SEASONAL_COLUMN] = value
    if open_wide is None or shut_wide != open_wide:
        return [f"the Galactic Disaster column is {shut_wide}px wide shut "
                f"and {open_wide}px with {shelf}'s shelves drawn. Every "
                f"gap between the columns takes up the difference, so "
                f"the tab shifts when the season ends and back when the "
                f"next shop opens."]
    return []


def _checklist_block_is_tall_enough(tab):
    """A column's fixed height has to match what the Text lays out.

    The rows live in a Text inside a frame with `pack_propagate(False)`
    and a height in PIXELS, so nothing pushes back when the sum is
    wrong: Tk clips whatever does not fit off the bottom and the column
    simply ends a row early. Three pitches feed it -- an ordinary row,
    a block boundary, a checkbox -- and `ROW_TAG_PITCH` is the one
    table both the tags and the height are built from.

    **And a checkbox row is TALLER than a text one**, the embedded
    widget rather than the font setting the line. Sizing every row at
    the font's `linespace` lost three pixels per checkbox and clipped
    whole shops off the foot of the Weekly and Monthly columns.

    So this holds the ends together three ways: every tag the Text
    configures carries the `spacing1` the table says, a column's
    computed height equals the pitches of the rows it contains, and
    the Text's own laid-out lines fit inside the block reserved for
    them.

    Returns a list of complaints.
    """
    import tkinter as tk
    import tkinter.font as tkfont
    from ui.scaling import px
    from ui.tabs import checklist_tab as mod
    from views import checklist as view
    out = []

    texts = [widget for frame in tab._column_frames
             for widget in _descendants(frame)
             if isinstance(widget, tk.Text)]
    if not texts:
        return ["the Checklist built no row blocks, so nothing about "
                "their height can be checked."]

    for tag, pitch in mod.ROW_TAG_PITCH.items():
        got = texts[0].tag_cget(tag, "spacing1")
        if int(got or 0) != px(pitch):
            out.append(
                f"the {tag!r} rows are drawn at spacing1 {got!r} where "
                f"ROW_TAG_PITCH says {px(pitch)}. That table is what "
                f"`_block_height` adds up, so the block is sized for rows "
                f"the Text does not draw and Tk clips the difference.")
    # **A checkbox row's own tags**, which is where this last went
    # wrong. `window_create` takes no tags, and a line reads `spacing1`
    # and its tab stops off its FIRST character -- so a checkbox row
    # was styling its words and nothing else. The pitch did nothing,
    # and changed nothing visible when it moved, which is as quiet as
    # a layout bug gets.
    for text in texts:
        last = int(text.index("end-1c").split(".")[0])
        for line in range(1, last + 1):
            start = "%d.0" % line
            if not text.dump(start, start + "+1c", window=True):
                continue                      # not a checkbox row
            tags = set(text.tag_names(start))
            if not tags & set(mod.ROW_TAG_PITCH):
                out.append(
                    f"the checkbox on line {line} carries tags {sorted(tags)}, "
                    f"with no pitch tag among them. `window_create` leaves "
                    f"an untagged character and the line takes its spacing "
                    f"from that one, so the row loses it.")
                break

    # And the height itself, against the rows a column really holds.
    line = tkfont.Font(font=mod.ROW_FONT).metrics("linespace")
    box = tab._checkbox_line()
    for title, rows in view.columns_for({}, None, 0, None):
        if not rows:
            continue
        want, above = 0, None
        for key, label, _widest in rows:
            want += (box if view._is_shop(key) else line)
            want += px(mod.ROW_TAG_PITCH[view._row_tags(key, above)[0]])
            # A heading whose words take two lines: `_label_lines`.
            want += (len(view._label_lines(key, label)) - 1) * (
                line + px(mod.ROW_TAG_PITCH[view.HEAD_LINE_TAG]))
            above = key
        got = tab._block_height(rows)
        if got != want:
            out.append(
                f"the {title!r} column reserves {got}px for {len(rows)} "
                f"rows where their own pitches come to {want}px. A short "
                f"block clips its last row and nothing reports it.")

    return out


def _tooltip_columns_align(root, colors):
    """A two-column tip's values line up, and its payload can be lazy.

    Two things that fail QUIETLY. A value column drawn as one Label per
    row would align only while every label happened to be the same
    width, and the wrong reading would look like the right one beside a
    different name. And a tip bound to something that changes has to
    read its content at HOVER time -- a callable resolved when the
    binding was made would freeze the figures that were on screen then,
    and a stale tooltip looks exactly like a fresh one.

    Built against an unmapped frame and measured there. Putting a real
    tip up to check it would mean a window on the maintainer's screen.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.scaling import px
    from ui.utils.tooltip import Tooltip, ROW_GAP
    out = []
    tips = Tooltip(colors)

    if Tooltip.content(lambda: "late") != "late":
        out.append(
            "Tooltip.content does not call a callable payload, so a tip "
            "bound to something that changes shows whatever it said when "
            "the binding was made.")
    if Tooltip.content("plain") != "plain":
        out.append("Tooltip.content mangles a plain string payload.")

    holder = tk.Frame(root)
    rows = (("Average per week:", "776 Policy Point"),
            ("Average per year:", "40467 Policy Point"))
    body = tips._columns(holder, rows)
    labels = [w for w in body.winfo_children() if isinstance(w, tk.Label)]
    if len(labels) != len(rows[0]):
        out.append(
            f"a two-column tip built {len(labels)} labels for "
            f"{len(rows[0])} columns. One Label per COLUMN is what makes "
            f"the values line up without anything being measured; one per "
            f"cell aligns only by accident.")
    else:
        for at, (label, column) in enumerate(zip(labels, zip(*rows, strict=True), strict=True)):
            if label.cget("text") != "\n".join(column):
                out.append(
                    f"column {at} reads {label.cget('text')!r}, not its own "
                    f"cells joined by newline. A column out of step with "
                    f"the other puts a value beside the wrong label.")
            if int(label.cget("wraplength") or 0):
                out.append(
                    f"column {at} wraps. A wrapped cell takes one column "
                    f"out of step with the other and nothing on screen "
                    f"says which line belongs to which.")
        gap = str(labels[1].pack_info().get("padx"))
        if gap != str(px((ROW_GAP, 0))):
            out.append(
                f"the value column sits {gap!r} from the labels where "
                f"ROW_GAP asks for {px((ROW_GAP, 0))!r}. That pad IS the "
                f"`label -> its element` gap for every tip drawn this way.")
        # **And nothing of the Labels' own sits in that gap.** A
        # tk.Label's box is wider than its words by its padding and
        # its border, on each side -- so any left on these two lands
        # between the columns and the pad above stops being what the
        # eye measures.
        for at, label in enumerate(labels):
            slack = [int(label.cget(option) or 0)
                     for option in ("padx", "borderwidth")]
            if any(slack):
                out.append(
                    f"tip column {at} carries padx/borderwidth {slack}, "
                    f"which widens its box past its words. Six pixels "
                    f"of that fall between the columns, on top of the "
                    f"{px(ROW_GAP)} ROW_GAP is asking for.")
        # **Labels read left, values read RIGHT.** The rows above are
        # a four-figure sum under a five-figure one, which is the case
        # it is for: left-justified they start together and the digits
        # land in the wrong places.
        want = {0: "left", 1: "right"}
        for at, label in enumerate(labels):
            if str(label.cget("justify")) != want[at]:
                out.append(
                    f"tip column {at} is justified "
                    f"{str(label.cget('justify'))!r}, not {want[at]!r}. "
                    f"A value column ragged on the RIGHT puts a shorter "
                    f"figure's digits out of line with a longer one's.")
    holder.destroy()
    return out


def _a_seasonal_tick_outlives_its_season(tab):
    """A Galactic Disaster tick must survive the season turning over.

    Every one of that shop's product ids carries its season --
    `disaster_s04_14` becomes `disaster_s05_14` -- so a tick stored
    under one is lost the day the next season opens, and every shelf
    the user had unticked comes back ticked. Nothing about that looks
    broken: the rows are all there, reading their defaults.

    So the settings store the OFFER -- the item, how many a purchase
    gives, and the price -- and this renames a whole season's
    products to prove the answers follow.

    Returns a list of complaints.
    """
    from views import checklist as mod

    out = []
    live = (tab._definitions or {}).get(mod.SEASONAL_SHOP_CATEGORY) or {}
    # The newest season with shelves on the wire: between seasons the
    # live one has none listed yet.
    season = mod._shelf_season(getattr(tab.optimizer, "raw_data", None) or {})
    mine = {product: define for product, define in live.items()
            if season and str(product).startswith(season)}
    if not mine:
        return ["no seasonal shop products to rename, so this is "
                "watching nothing."]

    # The same shelves under next season's spelling.
    ahead = season[:-2] + "%02d" % (int(season[-2:]) + 1)
    renamed = {product.replace(season, ahead): dict(define, id=product.replace(
        season, ahead)) for product, define in mine.items()}

    was = tab._definitions
    try:
        for product in sorted(mine):
            tab._definitions = {mod.SEASONAL_SHOP_CATEGORY: mine}
            here = tab._tracking_id(product)
            tab._definitions = {mod.SEASONAL_SHOP_CATEGORY: renamed}
            later = tab._tracking_id(product.replace(season, ahead))
            if here != later:
                out.append(
                    f"{product} is stored under {here!r} and its {ahead} "
                    f"twin under {later!r}. Every tick on this shop is "
                    f"lost the day the season turns.")
                break
            if season in str(here):
                out.append(
                    f"{product} is stored under {here!r}, which names "
                    f"the season. The id changes every season and the "
                    f"tick goes with it.")
                break
    finally:
        tab._definitions = was
    # And a shop whose ids outlive a season is still stored under them.
    for product in ("town_shop_goods_005", "card_factor_4"):
        if tab._define_of(product) and tab._tracking_id(product) != product:
            out.append(
                f"{product} is stored under "
                f"{tab._tracking_id(product)!r} rather than its own id. "
                f"Only the seasonal shop renames its products, and "
                f"rewriting the others' keys would lose their ticks "
                f"instead.")
    return out


def _checklist_short_names_keep_their_tip(tab):
    """A row whose name is cut short has to carry the full one.

    `SHORT_NAMES` trades words for column width, and the only thing
    giving them back is the checkbox's own tooltip. A shortened row
    with no tip is a product named by an ellipsis, which is worse than
    the long name it replaced -- and nothing about it looks wrong.

    The tip is bound to the WIDGET rather than to a line, so it follows
    the product wherever ticking sorts it; that is what this reads.

    Returns a list of complaints.
    """
    from views import checklist as mod
    out = []
    for res_id, short in mod.SHORT_NAMES.items():
        full = mod.item_name(res_id)
        if not full:
            out.append(
                f"SHORT_NAMES shortens item {res_id}, which `item_names` "
                f"does not name -- so the tip would have nothing to say "
                f"and the row would read as an ellipsis with no product.")
        elif len(short) >= len(full):
            out.append(
                f"SHORT_NAMES turns {full!r} into {short!r}, which is no "
                f"shorter. The table costs a tooltip and buys nothing.")
    shortened = set(mod.SHORT_NAMES.values())
    seen = 0
    for boxes in tab._boxes.values():
        for box in boxes:
            words = str(box.cget("text"))
            if not any(words.startswith(short) for short in shortened):
                continue
            seen += 1
            if not box.bind("<Enter>"):
                out.append(
                    f"the shop row {words!r} is a shortened name with no "
                    f"hover binding, so the full name is nowhere on the "
                    f"tab.")
                break
    if mod.SHORT_NAMES and tab._boxes and not seen:
        out.append(
            "no shop row on the Checklist carries a shortened name, so "
            "nothing here was checked. Either SHORT_NAMES no longer "
            "matches anything the shops sell, or the labels stopped "
            "going through `product_label`.")
    return out


def _disaster_rows_light(tab):
    """A requirement's Equipment name is red, a combatant's purple and
    its button's words a green line of their own, lit or not; on its
    Event the rest of its words are orange under those, and its page
    scrolls to it, once.

    Drawn from a hand-made `Board`, so this holds the drawing whatever
    the snapshot holds. Returns a list of complaints.
    """
    import tkinter as tk
    import disaster_challenges as dc
    from ui.tabs import disaster_tab as mod
    from views import disaster as view
    out = []
    words = "Obtain equipment Hammer with Nine, not Ninety"

    def draw(lit, extra=()):
        tab._draw(dc.Board("disaster_s09", (dc.Page(
            "disaster_ingame", "Page", 0, 3, False,
            (dc.Row("r1", "Clear it", None),
             dc.Row("r2", words, None, (dc.Option("Take it", "", None),
                                        dc.Option("Leave it", "", None)),
                    ("Hammer",), lit, ("Nine",)),
             dc.Row("r3", "Then this", None)) + extra, ()),), None))

    text = tab._columns["disaster_ingame"][4]
    seen = []
    tab.is_hidden = lambda: False
    text.see = seen.append
    try:
        draw(False)
        lines = text.get("1.0", "end-1c").split("\n")
        if lines != ["Clear it", words, "> Take it", "> Leave it",
                     "Then this"]:
            out.append(f"a requirement with options reads {lines}: each "
                       f"button's words take a line under its words")
        hammer = "2.%d" % words.index("Hammer")
        if view.EQUIPMENT_TAG not in text.tag_names(hammer):
            out.append("an Equipment name is not marked red")
        if view.EQUIPMENT_TAG in text.tag_names("2.0"):
            out.append("a requirement's other words are marked as Equipment")
        nine = "2.%d" % words.index("Nine")
        if view.COMBATANT_TAG not in text.tag_names(nine):
            out.append("a combatant name is not marked purple")
        if view.COMBATANT_TAG in text.tag_names(
                "2.%d" % words.index("Ninety")):
            out.append("a combatant name was marked inside a longer word")
        for line in ("3.0", "4.0"):
            tags = text.tag_names(line)
            if view.OPTION_TAG not in tags:
                out.append("a button's words are not marked green")
            if set(tags) & set(mod.LINE_PITCH):
                out.append("a button's line takes a requirement's pitch: it "
                           "reads as a requirement of its own")
        for tag, colour in ((view.EQUIPMENT_TAG, view.EQUIPMENT_COLOUR),
                            (view.COMBATANT_TAG, view.COMBATANT_COLOUR),
                            (view.OPTION_TAG, view.OPTION_COLOUR),
                            (view.LIT_TAG, view.LIT_COLOUR)):
            if str(text.tag_cget(tag, "foreground")) != tab.colors[colour]:
                out.append(f"{tag} is not drawn {colour}")
        if view.LIT_TAG in text.tag_names("2.0") or seen:
            out.append("a requirement off its Event reads lit")
        draw(True)
        if view.LIT_TAG not in text.tag_names("2.0"):
            out.append("a requirement on its Event is not lit")
        if view.LIT_TAG in text.tag_names("1.0") \
                or view.LIT_TAG in text.tag_names("5.0"):
            out.append("a requirement off the Event lit with its neighbour")
        names = list(text.tag_names(hammer))
        if {view.EQUIPMENT_TAG, view.LIT_TAG} <= set(names) and \
                names.index(view.EQUIPMENT_TAG) < names.index(view.LIT_TAG):
            out.append("a lit row's orange covers its Equipment name")
        names = list(text.tag_names(nine))
        if {view.COMBATANT_TAG, view.LIT_TAG} <= set(names) and \
                names.index(view.COMBATANT_TAG) < names.index(view.LIT_TAG):
            out.append("a lit row's orange covers its combatant's name")
        if view.LIT_TAG in text.tag_names("3.0"):
            out.append("a lit row's orange covers the button's green")
        if seen != ["2.0"]:
            out.append(f"a row just lit scrolled to {seen}, not its own "
                       f"line: a long page hides it below the window's foot")
        del seen[:]
        draw(True, extra=(dc.Row("r4", "One more", None),))
        if seen:
            out.append("a rewrite with the same row lit scrolled again: the "
                       "reader's place is lost every time a score moves")
        draw(False)
        if view.LIT_TAG in text.tag_names("2.0"):
            out.append("a requirement stayed lit off its Event")
        out.extend(_disaster_variants_drawn(tab, text, dc, mod))
    finally:
        del text.see
        try:
            del tab.is_hidden
        except AttributeError:
            pass
        if tab._tick_after is not None:
            try:
                tab.frame.after_cancel(tab._tick_after)
            except tk.TclError:
                pass
    return out


def _disaster_variants_drawn(tab, text, dc, mod):
    """Where a requirement's buttons are on different variants of one
    Unidentified Area, each names its own in grey after its words, and
    while the player stands on one variant a button on another is grey.
    Returns a list of complaints."""
    out = []
    tab._draw(dc.Board("disaster_s09", (dc.Page(
        "disaster_ingame", "Page", 0, 1, False,
        (dc.Row("r1", "Obtain the pendant", None,
                (dc.Option("Agree", "Faith 1", True),
                 dc.Option("Show", "Faith 2", False)), (), True, ()),),
        ()),), None))
    lines = text.get("1.0", "end-1c").split("\n")
    if lines != ["Obtain the pendant", "> Agree (Faith 1)",
                 "> Show (Faith 2)"]:
        out.append(f"a requirement whose buttons are on two variants reads "
                   f"{lines}: each button names its variant after its "
                   f"words")
        return out
    if mod.OPTION_TAG not in text.tag_names("2.0"):
        out.append("the button on the variant stood on is not green")
    shown = text.tag_names("3.0")
    if mod.AWAY_TAG not in shown or mod.OPTION_TAG in shown:
        out.append(f"the button on another variant than the one stood on "
                   f"reads tagged {shown}, not grey")
    where = "2.%d" % lines[1].index("(")
    if mod.VARIANT_TAG not in text.tag_names(where):
        out.append("a button's variant is not marked grey")
    for tag in (mod.AWAY_TAG, mod.VARIANT_TAG):
        if str(text.tag_cget(tag, "foreground")) != tab.colors["fg_dim"]:
            out.append(f"{tag} is not drawn fg_dim")
    return out


def _disaster_pages_move_when_finished(tab):
    """A finished page's heading leaves its column for the one at the
    right, green, its count blinking while a reward waits; an open page
    keeps its column, its count orange with a reward waiting, its words
    and locked lines in its Text, a list's items on a tip.

    The tab is drawn from a hand-made `Board`, so this holds the drawing
    whatever the snapshot holds. Returns a list of complaints.
    """
    import tkinter as tk
    import disaster_challenges as dc
    from ui.tabs import disaster_tab as mod
    from views import disaster as view
    out = []
    page = lambda key, done, total, unclaimed, rows=(), locked=(): dc.Page(  # noqa: E731
        key, key.title(), done, total, unclaimed, rows, locked)
    board = dc.Board("disaster_s09", (
        page("disaster_collection", 1, 3, True,
             rows=(dc.Row("a1", "Do the first thing", None),
                   dc.Row("a2", "Collect them all", ("Owl", "Bat"))),
             locked=("1 Part 2 achievement",)),
        page("disaster_ingame", 2, 4, False,
             rows=(dc.Row("c1", "Clear it", None),)),
        page("disaster_battle", 5, 5, True),
        page("penalty", 3, 3, False)), None)
    tab.is_hidden = lambda: False
    try:
        # Every page open first, so a page finishing has a column to
        # leave.
        tab._draw(dc.Board("disaster_s09", tuple(
            page(key, 0, 1, False) for key in dc.PAGES), None))
        tab._draw(board)
        orange = [tab.colors.get(n, n) for n in mod.WARN_BLINK_COLOURS]
        for key in ("disaster_battle", "penalty"):
            if tab._columns[key][0].winfo_manager():
                out.append(f"the finished page {key!r} kept its column on "
                           f"the Galactic Disaster tab")
            if not tab._finished[key][0].winfo_manager():
                out.append(f"the finished page {key!r} has no heading in the "
                           f"column of finished pages")
        for half in tab._finished["disaster_battle"][1:]:
            if half not in tab._blinking or str(
                    half.cget("foreground")) not in orange:
                out.append("a finished page with a reward waiting does not "
                           "blink its count orange")
        for half in tab._finished["penalty"][1:]:
            if half in tab._blinking or str(half.cget("foreground")) \
                    != tab.colors[view.FINISHED_COLOUR]:
                out.append("a finished page with nothing waiting is not "
                           "green")
        halves = [w.cget("text") for w in tab._finished["disaster_battle"][1:]]
        if halves != ["5", "/5"]:
            out.append(f"a finished page's count reads {halves}, not the "
                       f"done figure and `/total` in a column each")
        rows = [int(tab._finished[k][0].grid_info().get("row", -1))
                for k in ("disaster_battle", "penalty")]
        if rows != sorted(rows) or len(set(rows)) != 2:
            out.append("the finished pages do not stack in the game's order")
        columns = {int(tab._finished[k][n].grid_info().get("column", -1))
                   for k in ("disaster_battle", "penalty") for n in (1, 2)}
        if columns != {1, 2}:
            out.append("the finished pages' counts are not in one pair of "
                       "columns, so their slashes do not line up")
        cells = [sum(int(p) for p in re.findall(
                     r"\d+", str(tab._columns[k][0].grid_info().get("padx"))))
                 for k in ("disaster_collection", "disaster_ingame")]
        if any(cells):
            out.append("an open page's column is padded inside its cell: "
                       "the uniform group then gives it less room than the "
                       "first column. The gap belongs to a spacer column")
        for key in ("disaster_collection", "disaster_ingame"):
            if tab._columns[key][0].winfo_manager() != "grid":
                out.append(f"the open page {key!r} lost its column")
        count = tab._columns["disaster_collection"][3]
        if str(count.cget("foreground")) != tab.colors[view.UNCLAIMED_COLOUR]:
            out.append("an open page with a reward waiting does not show "
                       "its count in orange")
        text = tab._columns["disaster_collection"][4]
        lines = text.get("1.0", "end-1c").split("\n")
        if lines != ["Do the first thing", "Collect them all",
                     "1 Part 2 achievement"]:
            out.append(f"the open page's Text reads {lines}")
        if view.TIP_PREFIX + "a2" not in text.tag_names("2.0"):
            out.append("a list achievement's words carry no tip")
        if view.LOCKED_TAG not in text.tag_names("3.0"):
            out.append("a locked line is not drawn dim")
        if text.tag_names("1.0")[:1] != (view.FIRST_TAG,) or \
                text.tag_names("2.0")[:1] != (view.ROW_TAG,):
            out.append("a page's first line does not take the heading's "
                       "pitch, or the next a requirement's")
        tab._draw(dc.Board("disaster_s09", (
            page("disaster_collection", 1, 3, False),), None))
        if tab._finished_frame.winfo_manager():
            out.append("the column of finished pages shows with no page "
                       "finished")
    finally:
        try:
            del tab.is_hidden
        except AttributeError:
            pass
        tab._blinking = []
        tab._blink_restart()
        if tab._tick_after is not None:
            try:
                tab.frame.after_cancel(tab._tick_after)
            except tk.TclError:
                pass
    return out


def _epione_marks_and_advises(tab):
    """A combatant newly broken down is selected and red in the list;
    clicking two openers, one each side, fills both cards and puts the
    advice on the better one; a second opener on one side takes that
    side's mark; a counseling since unmarks them; a combatant the client
    gives no counseling says so.

    Drawn from a hand-made snapshot and the check_epione counseling, so
    this holds the drawing whatever the snapshot holds. Returns a list
    of complaints.
    """
    import tkinter as tk
    import epione
    from ui.tabs import epione_tab as mod
    from views import epione as view
    from .check_epione import _held
    out = []
    first = "counseling_1003_01"
    raw = {"chaos_runs": [{"closed": 1, "stress": {"1": [25, 0, 0]}}],
           "characters": {
        "characters": [{"res_id": 1003, "psychosis_id": "psychosis_1",
                        "psychosis_exp": 10000},
                       {"res_id": 1, "psychosis_exp": 9100}],
        "counseling_archive": [{
            "res_id": 1003, "counseling_choice_list": [{
                "counseling_id": "1003_1", "counseling_story_choice_list": {
                    f"{first}_1": True, f"{first}_5": True}}]}]}}
    held = _held()
    real = epione.combatants
    kept = tab.context.optimizer
    epione.combatants = lambda r, owned, counseling=None: real(
        r, owned, {1003: held})
    tab.context.optimizer = SimpleNamespace(raw_data=raw, character_info={
        "Nia": SimpleNamespace(res_id=1003),
        "Nobody Of Any Name At All": SimpleNamespace(res_id=1)})
    colors = tab.colors

    def lines(slot, scenario=0):
        text = tab._blocks[scenario][2][slot]
        return text.get("1.0", "end-1c").split("\n")

    def fill(slot, scenario=0):
        return str(tab._blocks[scenario][2][slot].cget("bg"))

    # Another tab may be the notebook's selected one by now.
    tab.is_hidden = lambda: False
    try:
        # Another combatant showing: a new breakdown still takes over.
        tab._awaiting = set()
        tab._shown = 1
        tab.refresh_epione()
        if tab._shown != 1003:
            out.append(f"Epione: a combatant newly broken down was not "
                       f"selected (showing {tab._shown}): the one the next "
                       f"counseling is for is the one to show")
        if "awaiting" not in tab._done_tree.item("1003", "tags"):
            out.append("Epione: a combatant awaiting counseling is not red "
                       "in the list")
        from game_data.characters import get_character
        element = get_character(1003).get("attribute")
        if element not in tab._tree.item("1003", "tags"):
            out.append(f"Epione: a combatant's name does not carry its "
                       f"Element ({element}), the colour the Combatants tab "
                       f"names it in")
        if tab._done_tree.set("1", "done") != view.NO_COUNSELING:
            out.append("Epione: a combatant the client gives no counseling "
                       "is not listed with nothing to count")
        # The two lists meet with no inset at the join: each style's
        # padding is on its outer side alone.
        from tkinter import ttk as _ttk
        import re as _re
        joint = [[int(n) for n in _re.findall(r"-?\d+", str(
            _ttk.Style().lookup(name, "padding")))]
            for name in mod.LIST_STYLES]
        if len(joint) != 3 or any(
                left[2:3] != [0] or right[0:1] != [0]
                for left, right in _pairwise(joint)):
            out.append(f"Epione: the three lists' paddings read {joint}: "
                       f"an inset where two meet shows as a strip of window "
                       f"between their columns")
        # The breakdown gauge's columns: 1003 broken down reads 0 and 0;
        # the bare combatant at 9100 with one filed run of 25 stress
        # (500 a run) has 45 stress and 2 runs left, the second filling
        # it. Its name is wider than its column's heading.
        got = (tab._gauge_tree.item("1003", "values"),
               tab._gauge_tree.item("1", "values"))
        if [list(map(str, v)) for v in got] != [["0", "0"], ["45", "2"]]:
            out.append(f"Epione: the Stress left and Apx. runs columns "
                       f"read {got}, not (0, 0) for a combatant broken down "
                       f"and (45, 2) for one at 9100 with one run of 25 "
                       f"stress filed: see `epione.stress_left` and "
                       f"`runs_left`")
        # Every column as wide as its widest heading or value and
        # COLUMN_SPACE more, the scale's own.
        from tkinter import font as _tkfont
        style = _ttk.Style()
        head = _tkfont.Font(font=style.lookup("Treeview.Heading", "font")
                            or "TkHeadingFont")
        for tree, columns in zip(tab._trees, mod.LIST_COLUMNS, strict=True):
            body = _tkfont.Font(font=style.lookup(tree.cget("style"), "font")
                                or style.lookup("Treeview", "font")
                                or "TkDefaultFont")
            for key, title, _anchor in columns:
                widest = max([head.measure(title)] + [
                    body.measure(str(tree.set(iid, key)))
                    for iid in tree.get_children()])
                width = int(tree.column(key, "width"))
                if width != widest + mod.px(mod.COLUMN_SPACE):
                    out.append(f"Epione: the {title} column is {width} "
                               f"wide where its widest text is {widest}: "
                               f"each column fits its widest heading or "
                               f"value, COLUMN_SPACE beyond (`_fit_columns`)")
        if "Nightmare Mode makes no difference" not in view.RUNS_TIP:
            out.append("Epione: the Apx. runs heading's tip lost its words")
        # Every scenario's count stands in one column: the title column
        # held at the widest title's width, the same in every block.
        tab._align_counts()
        widths = {int(block[1][0].master.grid_columnconfigure(0)["minsize"])
                  for block in tab._blocks}
        if len(widths) != 1 or not min(widths):
            out.append(f"Epione: the scenario titles' columns are held at "
                       f"{sorted(widths)}: one width, the widest title's, "
                       f"lines every count up")
        # Picking a row in the counts' list picks it in the names' too.
        tab._done_tree.selection_set("1")
        tab._on_select(tab._done_tree)
        if tab._tree.selection() != ("1",) or tab._shown != 1:
            out.append("Epione: a row picked in the Completed column left "
                       "the name column on another row")
        tab._select(1003)
        # Opener 1's follow-ups cure 105 and 85: the best tier's colour on
        # the first's `100%`, the next tier's on the second's `85%`.
        card = tab._blocks[0][2][0]
        for needle, tier in (("100%", 0), ("85%", 1)):
            where = card.search(needle, "1.0", tk.END)
            if not where or view.TIER_TAG % tier not in card.tag_names(where):
                out.append(f"Epione: the cure {needle} does not carry tier "
                           f"{tier}'s colour: a cure's colour says the "
                           f"Affinity it pays")
        if card.get("2.0", "2.end") != "words1" \
                or view.CENTRED_TAG not in card.tag_names("2.0"):
            out.append(f"Epione: a card's second line reads "
                       f"{card.get('2.0', '2.end')!r}: the opener's words, "
                       f"centred, under its label")
        tab._on_card(0, 0)
        tab._on_card(0, 2)
        if fill(0) != colors[view.OFFERED_FILL] \
                or fill(2) != colors[view.OFFERED_FILL] \
                or fill(1) != colors[view.CARD_FILL]:
            out.append(f"Epione: after marking openers 1 and 3 the cards are "
                       f"filled {[fill(s) for s in range(4)]}: the two "
                       f"marked take the offered fill, the rest their own")
        advised, other = lines(2)[-1], lines(0)[-1]
        if not advised.startswith(view.WHIFFS_ADVISED.split("%")[0]) \
                or not other.endswith("whiffs to come") \
                or other.startswith(view.WHIFFS_ADVISED.split("%")[0]):
            out.append(f"Epione: the offered cards end {other!r} and "
                       f"{advised!r}: opener 3 keeps both sides two openers "
                       f"deep and is the pick, each card saying its whiffs "
                       f"to come")
        tab._on_card(0, 1)
        if fill(0) != colors[view.CARD_FILL] \
                or fill(1) != colors[view.OFFERED_FILL]:
            out.append("Epione: marking opener 2 left opener 1 marked too: "
                       "the game offers one opener a side, so a second on "
                       "one side takes its mark")
        raw["characters"]["counseling_archive"][0][
            "counseling_choice_list"][0]["counseling_story_choice_list"].update(
            {f"{first}_2": False, f"{first}_7": False})
        tab.refresh_epione()
        if any(fill(s) != colors[view.CARD_FILL] for s in range(4)) \
                or any("whiffs" in lines(s)[-1] for s in range(4)):
            out.append("Epione: a counseling since the openers were marked "
                       "left them marked: the next counseling deals anew")
        tab._select(1)
        if str(tab._note.cget("text")) != view.NOT_KNOWN % "Nobody Of Any Name At All":
            out.append(f"Epione: a combatant the client gives no counseling "
                       f"reads {tab._note.cget('text')!r}")
    except (tk.TclError, LookupError, AttributeError) as e:
        out.append(f"Epione: the tab broke drawing a hand-made combatant: "
                   f"{type(e).__name__}: {e}")
    finally:
        epione.combatants = real
        tab.context.optimizer = kept
        del tab.is_hidden
    return out


def _checklist_blinks_while_due(tab):
    """Something about to be lost blinks, and nothing else does.

    A row segment in `SOON` and a period heading in its last day swap
    between the two `BLINK_COLOURS` each step, a segment in `WARN_BLINK`
    between the two `WARN_BLINK_COLOURS` -- and blinks with no SOON on
    the tab; the Daily heading, which is always in its last day, holds
    still; and with nothing due the blink stops on its bright ink rather
    than leaving a timer running or a row stuck dark.

    Returns a list of complaints.
    """
    from ui.tabs import checklist_tab as mod
    from views import checklist as view
    out = []
    ink = [tab.colors.get(name, name) for name in mod.BLINK_COLOURS]
    orange = [tab.colors.get(name, name) for name in view.WARN_BLINK_COLOURS]
    texts = [text for text, _rows in tab.column_texts.values()]

    def soon_inks():
        return {str(text.tag_cget(view.SOON, "foreground")) for text in texts}

    def warn_inks():
        return {str(text.tag_cget(view.WARN_BLINK, "foreground"))
                for text in texts}

    # Patched on the TAB module: `_fill_period_headings` is the tab's and
    # calls the two through its own import from views.checklist, which a
    # patch on the view would not reach.
    period_left, subtext = mod._period_left, mod.disaster_subtext
    # Every heading an hour from its end: the last quarter, last day.
    mod._period_left = lambda title, raw, now: (3600, 86400)
    mod.disaster_subtext = lambda raw, now: ("1h left", 0.01, 3600)
    # The tab is not the one the checks' notebook shows, and a hidden
    # tab's blink stops on its next step -- tested last, below.
    tab.is_hidden = lambda: False
    try:
        tab._fill_period_headings({})
        tab._blink_restart({"k": [("x", view.SOON)]})
        labels = tab._period_labels
        still = [t for t in view.STILL_HEADINGS if labels[t] in
                 tab._blink_labels]
        moving = [t for t in labels if t not in view.STILL_HEADINGS
                  and labels[t] not in tab._blink_labels]
        if still or moving:
            out.append(f"in their last day, headings {still} blink and "
                       f"{moving} hold still. Every heading but "
                       f"{sorted(view.STILL_HEADINGS)} blinks.")
        if tab._blink_after is None or soon_inks() != {ink[0]}:
            out.append(f"with a SOON segment drawn, the blink is "
                       f"{'not ' if tab._blink_after is None else ''}"
                       f"running and SOON is drawn in {soon_inks()}, not "
                       f"{ink[0]}.")
        tab._blink_step()
        heads = {str(label.cget("foreground"))
                 for label in tab._blink_labels}
        if soon_inks() != {ink[1]} or heads != {ink[1]}:
            out.append(f"one blink step draws SOON in {soon_inks()} and "
                       f"the headings in {heads}, not {ink[1]}.")
        tab.is_hidden = lambda: True
        tab._blink_step()
        if tab._blink_after is not None or soon_inks() != {ink[0]}:
            out.append("a step while another tab shows keeps the blink "
                       "running, or stops it on its dark ink. Showing "
                       "the tab redraws it, and the redraw restarts it.")
        tab.is_hidden = lambda: False
        tab._blink_labels = []
        tab._blink_restart({"k": [("x", view.WARN_BLINK)]})
        if tab._blink_after is None or warn_inks() != {orange[0]}:
            out.append(f"with only a WARN_BLINK segment drawn, the blink "
                       f"{'does not run' if tab._blink_after is None else 'runs'}"
                       f" with WARN_BLINK in {warn_inks()}: it should run, "
                       f"from {orange[0]}, or a Delegation Module two to "
                       f"three days out holds still.")
        tab._blink_step()
        if warn_inks() != {orange[1]}:
            out.append(f"one blink step draws WARN_BLINK in {warn_inks()}, "
                       f"not {orange[1]}.")
        tab._blink_restart({"k": [("x", view.TODO)]})
        if tab._blink_after is not None or soon_inks() != {ink[0]} \
                or warn_inks() != {orange[0]}:
            out.append("with nothing due the blink keeps running, or "
                       "stops on a dark ink.")
    finally:
        del tab.is_hidden
        mod._period_left, mod.disaster_subtext = period_left, subtext
        tab.refresh_checklist()
        if tab._blink_after is not None:
            tab.frame.after_cancel(tab._blink_after)
            tab._blink_after = None
    return out


def _checklist_recalls_a_finished_streak(tab):
    """A streak the game ended reads finished on the next session too.

    `completed` arrives on one wire reply and never again -- the login
    that follows sends a row identical to a streak merely claimed for
    today. So the tab records it and hands it back, and this is both
    halves: a row carrying the flag is remembered, and a row without
    it gets the flag back.

    Returns a list of complaints.
    """
    from views import checklist as mod
    manager = getattr(tab.context, "checklist_manager", None)
    if manager is None:
        return ["the Checklist tab was built with no manager, so the "
                "streak memory was never reached."]
    out = []
    was = dict(manager.streaks)
    try:
        # The claim's row, carrying the flag.
        raw = {mod.ATTENDANCE_FIELD: [
            {"event_id": "check_streak", "received_days": 7,
             "current_days": 7, mod.ATTENDANCE_OVER: True}]}
        tab._recall_streaks(raw)
        if not manager.streak_finished("check_streak"):
            out.append(
                "a streak arriving with `completed` was not remembered. It "
                "is said once, so a session that does not record it loses "
                "the answer for the rest of the event.")

        # The next session's row, without it.
        raw = {mod.ATTENDANCE_FIELD: [
            {"event_id": "check_streak", "received_days": 7,
             "current_days": 7}]}
        tab._recall_streaks(raw)
        if not raw[mod.ATTENDANCE_FIELD][0].get(mod.ATTENDANCE_OVER):
            out.append(
                "a remembered streak did not get its `completed` back, so "
                "it reads as unfinished from the next login onwards.")

        # And a streak nobody finished stays unfinished.
        raw = {mod.ATTENDANCE_FIELD: [
            {"event_id": "check_other", "received_days": 3,
             "current_days": 3}]}
        tab._recall_streaks(raw)
        if raw[mod.ATTENDANCE_FIELD][0].get(mod.ATTENDANCE_OVER):
            out.append(
                "a streak nobody has finished came back finished.")
    finally:
        manager.streaks = was
        manager._write()
    return out


def _checklist_heading_totals_are_marked(tab):
    """A shop heading's name and total carry the hover; the tail does not.

    Three claims, and each fails invisibly. The hover has to reach BOTH
    the shop's name and its figures, since either is what a reader
    points at. It must NOT reach what follows them -- the Sortie shop's
    heading also carries a countdown, and a tip about currency rates
    over a deadline is an answer to a question nobody asked. And the
    total takes its own shade of the two verdicts, which is the only
    thing separating a heading's answer from its products'.

    Returns a list of complaints.
    """
    from views import checklist as mod
    out = []
    seen = 0
    for title, (text, rows) in tab.column_texts.items():
        # The line each row's total sits on: a heading's words can take
        # two (`_label_lines`), and its total hangs off the last.
        lines, line = [], 0
        for key, label, _widest in rows:
            line += len(mod._label_lines(key, label))
            lines.append(line)
        for at, (key, _label, _widest) in enumerate(rows):
            if not key.startswith(mod.SHOP_HEAD_PREFIX):
                continue
            line = lines[at]
            tab_at = text.search("\t", "%d.0" % line, "%d.end" % line)
            if not tab_at:
                continue                    # no total and no countdown
            # **A heading with nothing to count draws `NO_DATA`**, and a
            # placeholder has no verdict to shade and no rates to
            # explain. Demanding the marks on it reports faults against
            # a heading that is drawn exactly right -- which is every
            # shop heading when no capture has been loaded.
            if text.get(tab_at + "+1c",
                        "%d.end" % line).startswith(mod.NO_DATA):
                continue
            want = mod.SHOP_TIP_PREFIX + key
            seen += 1
            words = set(text.tag_names("%d.0" % line))
            total = set(text.tag_names(tab_at + "+1c"))
            if want not in words or want not in total:
                out.append(
                    f"the {title!r} heading {key!r} carries its hover on "
                    f"{sorted(words & {want})} of its name and "
                    f"{sorted(total & {want})} of its total. Both are what "
                    f"a reader points at.")
            shades = total & set(mod.HEAD_STATE_TAGS.values())
            if not shades:
                out.append(
                    f"the {title!r} heading {key!r} draws its total in "
                    f"{sorted(total)}, with none of HEAD_STATE_TAGS among "
                    f"them -- so a heading's verdict is inked the same as "
                    f"the rows it answers for.")
            tail = text.search("\t", tab_at + "+1c", "%d.end" % line)
            if tail and want in set(text.tag_names(tail + "+1c")):
                out.append(
                    f"the {title!r} heading {key!r} puts its currency hover "
                    f"on the countdown after its total, which the rates say "
                    f"nothing about.")
    if not seen:
        said = ("no shop heading on the Checklist showed a total, so "
                "nothing here was checked. A check that cannot fail is "
                "not watching anything.")
        # With nothing captured there is nothing to total, and that is
        # the one case where the silence is honest.
        if newest_snapshot() is None:
            note(said)
        else:
            out.append(said)
    return out


def _checklist_rows_are_all_drawn(tab):
    """Every Checklist row has to FIT the block reserved for it.

    The two readings above agree with each other by sharing a formula.
    This one asks Tk what it actually laid out, which is the only way
    to catch the formula being wrong about a row -- as it was about a
    checkbox's height, losing three pixels a row until whole shops
    fell off the foot of a column with nothing to show for it.

    **`count -ypixels` answers only for a MAPPED widget**, so the
    window goes up at alpha 0 -- the app's own `_hide_until_ready`
    trick, and what `check_ui_scales` already measures through. It is
    mapped, so Tk lays it out; it is invisible, so nothing appears on
    the maintainer's screen.

    Returns a list of complaints.
    """
    import tkinter as tk
    out = []
    if not tab.column_texts:
        return out
    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Checklist")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.deiconify()
        root.update_idletasks()
    except tk.TclError as e:
        return [f"the Checklist could not be laid out for measuring: {e}"]
    try:
        for title, (text, _rows) in tab.column_texts.items():
            holder = text.master
            last = int(text.index("end-1c").split(".")[0])
            drawn = 0
            for line in range(1, last + 1):
                tall = text.count("%d.0" % line, "%d.0" % (line + 1),
                                  "ypixels")
                tall = tall[0] if isinstance(tall, tuple) else tall
                drawn += tall or 0
            if not drawn:
                out.append(
                    f"the {title!r} column laid out no pixels, so nothing "
                    f"here was measured. Either the block is empty or the "
                    f"window never mapped -- and a check that cannot fail "
                    f"is not watching anything.")
                continue
            reserved = int(holder.cget("height"))
            if drawn > reserved:
                out.append(
                    f"the {title!r} column's {last} rows lay out to "
                    f"{drawn}px inside a block reserved for {reserved}px. "
                    f"`pack_propagate(False)` clips the difference without "
                    f"a word, so the rows at the foot of that column are "
                    f"simply not drawn.")
    finally:
        root.withdraw()
    return out


# Short enough that a Checklist column cannot fit, which is the
# condition the wheel binding exists for. Under the app's own minimum
# on purpose -- see the function below.
SHORT_H = 400


def _a_wheel_over_a_checkbox_scrolls_its_column(tab):
    """The wheel has to reach the Text under an embedded checkbox.

    A column taller than the tab scrolls, and that is the only way to
    reach a row its foot has clipped. But a checkbox in a line is a
    WINDOW and the wheel stops at whatever the pointer is over, which
    on this tab is a checkbox for most of the column -- so the scroll
    works everywhere except where the user is likely to be pointing.

    Needs a MAPPED window, an unmapped Text having no view to move,
    and a SHORT one: a column with room for all its rows has nowhere
    to scroll and nothing to prove. The height here is deliberately
    under what the app allows, because what is being exercised is the
    binding rather than the layout -- at a supported size the tallest
    column happens to fit, and a check that waits for that to stop
    being true is a check that never runs.

    Goes up at alpha 0, like `_checklist_rows_are_all_drawn`.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.scaling import px, WINDOW_MIN_W
    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    out = []
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Checklist")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.geometry("%dx%d" % (px(WINDOW_MIN_W), px(SHORT_H)))
        root.deiconify()
        root.update_idletasks()
    except tk.TclError as e:
        return [f"the Checklist could not be laid out for measuring: {e}"]
    try:
        # A column the tab is too short for, which is the only one
        # with anywhere to scroll TO.
        for title, (text, _rows) in (tab.column_texts or {}).items():
            boxes = (tab._boxes or {}).get(title) or ()
            if not boxes or text.yview() == (0.0, 1.0):
                continue
            text.yview_moveto(0.0)
            root.update_idletasks()
            before = text.yview()
            # Delivered SYNCHRONOUSLY -- `event_generate` with no
            # `when` runs the binding before it returns. A full
            # `update()` here would also run every pending `after`,
            # and the Capture Log's own arrive on one.
            boxes[0].event_generate("<MouseWheel>", delta=-120)
            root.update_idletasks()
            after = text.yview()
            text.yview_moveto(0.0)
            if after == before:
                out.append(
                    f"a wheel turn over a checkbox in the {title!r} "
                    f"column moved nothing. The rows its foot clips can "
                    f"only be reached by scrolling, and a checkbox "
                    f"swallows the turn unless it is handed on.")
            return out
        out.append(
            "no Checklist column both overflows and holds a checkbox, so "
            "this is watching nothing.")
    finally:
        root.withdraw()
    return out


def _the_checklist_fits_its_window(tab):
    """Every Checklist column has to fit the DEFAULT window.

    The columns are fixed-width and the grid cannot shrink them, so a
    tab that outgrows the window does not reflow -- the last column
    simply runs off the right edge, and what is missing is invisible
    because there is nothing beside it to look short.

    **A column reserves more than it draws, and that is the trap.** A
    shop heading's line hangs off its own words rather than standing
    in the column of readings, so a heading counted in BOTH places
    reserves its widest countdown twice and the tab grows wider than
    anything on it. Nothing about that is visible until the total
    crosses the window's width.

    Measured with the window at the size the layout is designed for,
    mapped at alpha 0 like `_checklist_rows_are_all_drawn`.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.scaling import px, WINDOW_H, WINDOW_W

    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    out = []
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Checklist")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
        root.deiconify()
        root.update_idletasks()
    except tk.TclError as e:
        return [f"the Checklist could not be laid out for measuring: {e}"]
    try:
        holders = tab.frame.winfo_children()
        if not holders:
            return ["the Checklist tab built no children at all"]
        columns = sorted(holders[0].winfo_children(),
                         key=lambda w: w.winfo_rootx())
        if not columns:
            return ["the Checklist tab built no columns"]
        edge = root.winfo_rootx() + root.winfo_width()
        last = columns[-1]
        over = (last.winfo_rootx() + last.winfo_width()) - edge
        if over > 0:
            out.append(
                f"the Checklist's last column runs {over}px past the "
                f"right edge of a default-sized window. The columns are "
                f"fixed-width and the grid cannot shrink them, so what "
                f"is off the edge is simply not drawn.")
        # And they do not overlap each other, which is the other way a
        # tab too wide for its window shows up.
        for at in range(len(columns) - 1):
            gap = (columns[at + 1].winfo_rootx()
                   - (columns[at].winfo_rootx() + columns[at].winfo_width()))
            if gap < 0:
                out.append(
                    f"Checklist columns {at} and {at + 1} overlap by "
                    f"{-gap}px. Every column is as wide as its own widest "
                    f"row, so an overlap is the tab asking for more "
                    f"width than the window has.")
    finally:
        root.withdraw()
    return out


def _expiring_tips_sit_on_the_names(tab):
    """Each drawn Expiring Items name carries its own tip and nothing
    else does, and a rewrite adds no second handler.

    Called with the block holding every Time-Limited item a season's
    shop sells, in two columns: a second column's names follow a tab,
    which a tagged insert would pull into the underline.

    Returns a list of complaints.
    """
    import period_items
    from views.checklist import EXPIRING_TIP_PREFIX, EXPIRING_TIPS, item_name

    text, out = tab._expiring_text, []
    held = {}
    for res_id in range(3920033, 3920047):
        name = period_items.bare_name(item_name(res_id))
        held[EXPIRING_TIP_PREFIX + "expiring:%d" % res_id] = name
    for tag, name in held.items():
        ranges = text.tag_ranges(tag)
        spans = [text.get(start, end)
                 for start, end in zip(ranges[::2], ranges[1::2], strict=True)]
        if spans != [name]:
            out.append(f"{name!r}'s tip sits on {spans}, not on its name "
                       f"alone: the underline and the hover say where the "
                       f"tip is, and they end at the name.")
        if tab._expiring_tips.get(tag) != EXPIRING_TIPS.get(name):
            out.append(f"{name!r}'s tip says "
                       f"{tab._expiring_tips.get(tag)!r}, not "
                       f"{EXPIRING_TIPS.get(name)!r}.")
    tab._expiring_drawn = None
    tab.refresh_checklist()
    for tag, name in held.items():
        handlers = len(str(text.tag_bind(tag, "<Enter>", None))
                       .strip().splitlines())
        if handlers != 1:
            out.append(f"{name!r} holds {handlers} hover handlers after a "
                       f"rewrite: its tag outlives the text, so binding it "
                       f"again arms the tip once more per rewrite.")
    # The pointer on a name, through the Text's own hit test: what the
    # tags above are all for. Armed rather than shown, so no tip window.
    tab.frame.update_idletasks()
    armed = []
    kept = tab._tips.schedule
    tab._tips.schedule = lambda widget, words: armed.append(words)
    try:
        for tag, name in held.items():
            where = text.bbox(text.tag_ranges(tag)[0])
            if where is None:
                continue
            del armed[:]
            text.event_generate("<Motion>", x=where[0] + 1, y=where[1] + 1)
            if armed != [EXPIRING_TIPS.get(name)]:
                out.append(f"the pointer on {name!r} armed {armed}, not "
                           f"{[EXPIRING_TIPS.get(name)]}.")
    finally:
        tab._tips.schedule = kept
    return out


def _expiring_items_fit_under_the_columns(tab):
    """The Expiring Items block has to start just under the tallest
    column and end inside the window, with every line it reserves drawn.

    Its height is WORKED OUT rather than asked of Tk -- the room the
    tallest column leaves, in whole lines (`_expiring_fit`) -- so a
    formula wrong about a column's height or a line's pitch runs the
    block off the window's foot, where pack cuts it short and nothing on
    screen says which line went missing.

    Measured at the default window, mapped at alpha 0 like
    `_the_checklist_fits_its_window`, holding every Time-Limited item a
    season's shop sells: more than one column's worth, so the fit is
    what decides the layout.

    Returns a list of complaints.
    """
    import time
    import tkinter as tk
    from ui.scaling import px, WINDOW_H, WINDOW_W
    from ui.tabs.checklist_tab import COLUMNS_PADY, EXPIRING_BOTTOM

    raw = tab.optimizer.raw_data
    if not isinstance(raw, dict):
        return []
    kept = raw.get("inventory", None)
    ends = int(time.time()) + 30 * 24 * 3600
    inventory = dict(kept) if isinstance(kept, dict) else {}
    inventory["period_items"] = [
        {"res_id": res_id, "value": [{"count": 2, "end_time": ends}]}
        for res_id in range(3920033, 3920047)]
    raw["inventory"] = inventory
    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    out = []
    try:
        try:
            root.attributes("-alpha", 0.0)
            if str(tab.frame) not in notebook.tabs():
                notebook.add(tab.frame, text="Checklist")
            notebook.pack(fill=tk.BOTH, expand=True)
            notebook.select(tab.frame)
            root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
            root.deiconify()
            root.update_idletasks()
            tab.refresh_checklist()
            root.update_idletasks()
        except tk.TclError as e:
            return [f"the Checklist could not be laid out for measuring: {e}"]
        text, holder = tab._expiring_text, tab._expiring_holder
        lines = int(text.index("end-1c").split(".")[0])
        if lines >= len(range(3920033, 3920047)):
            out.append(
                f"fourteen Expiring Items took {lines} lines in one column "
                f"at the default window, so nothing here exercised the fit "
                f"that moves the rest into a second.")
        drawn = 0
        for line in range(1, lines + 1):
            tall = text.count("%d.0" % line, "%d.0" % (line + 1), "ypixels")
            drawn += (tall[0] if isinstance(tall, tuple) else tall) or 0
        if drawn > int(holder.cget("height")):
            out.append(
                f"the Expiring Items' {lines} lines lay out to {drawn}px "
                f"inside a block reserved for {holder.cget('height')}px; "
                f"the lines at its foot are clipped without a word.")
        # The height each column's rows RESERVE, not the one it was
        # given: the column's own foot, wherever pack put it.
        tallest = max(
            (frame.winfo_rooty() + frame.winfo_children()[-1].winfo_y()
             + int(frame.winfo_children()[-1].cget("height"))
             for frame in tab._column_frames
             if len(frame.winfo_children()) > 1),
            default=0)
        head = tab._expiring_head.winfo_rooty()
        under = px(COLUMNS_PADY[1]) + px(tab._tallest_column()[1])
        if head - tallest != under:
            out.append(
                f"the Expiring Items heading starts {head - tallest}px "
                f"under the foot of the tallest column, not the {under} "
                f"its pads put it at: the block is meant to start under "
                f"the lowest column, not hang from the window's foot.")
        # What the block ASKS for, not what it was given: pack cuts a
        # block too tall for the room down to the room.
        foot = tab.frame.winfo_rooty() + tab.frame.winfo_height()
        bottom = (tab._expiring.winfo_rooty()
                  + tab._expiring.winfo_reqheight() + px(EXPIRING_BOTTOM))
        if bottom > foot:
            out.append(f"the Expiring Items block asks for {bottom - foot}px "
                       f"more than the room down to the foot of the tab, "
                       f"which cuts its last lines off")
        out.extend(_expiring_tips_sit_on_the_names(tab))
    finally:
        if kept is None:
            raw.pop("inventory", None)
        else:
            raw["inventory"] = kept
        tab.refresh_checklist()
        root.withdraw()
    return out


def _a_marked_shop_heading_has_something_to_say(tab):
    """A shop heading is underlined only where a tip will appear.

    The underline and the query cursor are what the tab uses to say
    "there is more to read here", and `Tooltip.bind_tag` lays both on
    whatever tag it is given -- so a heading tagged out of habit
    advertises a tip that never comes. The free shelves are the case:
    a shop selling for no single currency has no rates and no bill, so
    there is nothing behind the mark.

    Nothing about it is visible from the data: the words look the same
    and the tip's absence reads as a slow hover.

    Returns a list of complaints.
    """
    import tkinter as tk
    from views.checklist import SHOP_HEAD_PREFIX, SHOP_TIP_PREFIX

    out = []
    marked = 0
    for title, (widget, rows) in (tab.column_texts or {}).items():
        for key, _label, _widest in rows:
            if not key.startswith(SHOP_HEAD_PREFIX):
                continue
            try:
                under = bool(int(widget.tag_cget(
                    SHOP_TIP_PREFIX + key, "underline") or 0))
            except (tk.TclError, ValueError):
                under = False
            has = key in (tab._shop_tips or {})
            marked += under
            if under and not has:
                out.append(
                    f"{key!r} in the {title!r} column is underlined and "
                    f"has no tip to show. The underline and the query "
                    f"cursor are the tab's promise of one.")
            if has and not under:
                out.append(
                    f"{key!r} in the {title!r} column has a tip and is "
                    f"not marked, so nothing on screen says to hover it.")
    if not marked:
        out.append(
            "no shop heading is marked as carrying a tip, so this is "
            "watching nothing -- either the tips stopped being bound or "
            "the tab built no shops.")
    return out


def _checklist_columns_come_first(tab):
    """The Checklist tab's columns frame must be its FIRST child.

    `ui/spacing_registry.py` reaches all four Checklist entries through
    `winfo_children()[0]`, which is CREATION order. Anything built on
    the tab ahead of the columns takes that slot, and the audit then
    reports four skips -- which reads like a green run, since a
    resolver that matches nothing is not a failure.

    The temporary mission listing is what makes this worth pinning: it
    is packed above the columns in the pack order and has to be created
    after them.

    Returns a list of complaints.
    """
    from views.checklist import COLUMNS as CHECKLIST_COLUMNS

    wanted = len(CHECKLIST_COLUMNS)
    children = tab.get_frame().winfo_children()
    if not children:
        return ["the Checklist tab built no children at all"]
    first = children[0]
    columns = [child for child in first.winfo_children()
               if child.winfo_class() in ("TFrame", "Frame")]
    if len(columns) != wanted:
        return [
            f"the Checklist tab's first child holds {len(columns)} column "
            f"frame(s), not {wanted}. The audit reaches every Checklist "
            f"gap through that child, and a resolver that finds nothing "
            f"SKIPS rather than failing -- so the four entries would go "
            f"quiet with the run still green."
        ]
    return []


def _follow_switch_sits_at_the_foot(tab):
    """The defaults switch sits at the foot of the Restore Defaults
    panel, its lines flush left: its bottom is no higher than the first
    column's, which is the panel's own.

    Packed under Window Size, or with its column left at its content's
    height, it floats up with nothing to say so, and a Checkbutton
    centres its lines unless told otherwise. Read off the tab laid out
    at alpha 0, as the Checklist's wheel check lays its own.

    Returns a list of complaints.
    """
    import tkinter as tk
    box = getattr(tab, "_follow_check", None)
    rows = getattr(tab, "_restore_rows", None)
    if box is None or rows is None:
        return ["the Setup & Settings tab holds no defaults switch to "
                "check (`_follow_check`, `_restore_rows`)."]
    out = []
    if str(box.cget("justify")) != "left":
        out.append("the defaults switch's lines are centred, not flush "
                   "left: a Checkbutton centres them unless told "
                   "`justify=tk.LEFT`.")
    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Setup & Settings")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.deiconify()
        root.update_idletasks()
        foot = rows.winfo_rooty() + rows.winfo_height()
        bottom = box.winfo_rooty() + box.winfo_height()
        if rows.winfo_height() <= 1:
            out.append("the Setup & Settings tab never laid out, so where "
                       "the defaults switch sits went unread.")
        elif bottom < foot:
            out.append(f"the defaults switch ends {foot - bottom}px above "
                       f"the Restore Defaults panel's foot, where its first "
                       f"column ends: it has floated up from the foot.")
    except tk.TclError as e:
        out.append(f"the Setup & Settings tab could not be laid out to "
                   f"read where its defaults switch sits: {e}")
    finally:
        root.withdraw()
    return out


def _setup_columns_hold_their_shape(tab):
    """The Setup & Settings tab's two columns, and what each is pinned to.

    The LEFT column is fixed to what the instructions need to read
    unwrapped, and `Setup Status`, the buttons and `Setup Instructions`
    all take that width. The RIGHT takes the rest, and its three panels
    share one width and one x.

    **None of that survives a stray `fill` or a lost
    `pack_propagate`.** A column that resumes sizing to its children
    still LOOKS laid out -- the panels are all still there, at widths
    nobody chose -- so the pinning is checked here rather than on a
    screen.

    Structural, because rendered geometry needs a mapped window: the
    configured width, the propagation flag, and which panels sit in
    which column. Returns a list of complaints.
    """
    from ui.tabs.setup_tab import SetupTab
    from views.setup import INSTRUCTIONS

    out = []

    def panels_in(widget, found=None):
        found = {} if found is None else found
        for child in widget.winfo_children():
            if child.winfo_class() == "TLabelframe":
                found[child.cget("text")] = child
            panels_in(child, found)
        return found

    # main_frame -> [header..., columns]; the columns frame is the one
    # holding two plain frames and nothing else.
    columns = None
    for frame in tab.get_frame().winfo_children():
        for child in frame.winfo_children():
            kids = child.winfo_children()
            if (len(kids) == 2
                    and all(k.winfo_class() == "TFrame" for k in kids)
                    and panels_in(child)):
                columns = child
    if columns is None:
        return ["the Setup & Settings tab has no two-column frame; the layout that "
                "pins Setup Instructions' width has gone."]

    left, right = columns.winfo_children()
    want = SetupTab._instructions_width()
    if int(left.cget("width")) != want:
        out.append(
            f"the Setup & Settings tab's left column is {left.cget('width')}px wide, "
            f"not the {want} the instructions need. That width is what "
            f"keeps the block from wrapping, and a wrapped line is not a "
            f"crash -- it just reads wrong.")
    left_panels = set(panels_in(left))
    right_panels = list(panels_in(right))
    if left_panels != {"Setup Status", "Setup Instructions", "Links"}:
        out.append(
            f"the Setup & Settings tab's left column holds {sorted(left_panels)}, not "
            f"Setup Status, Setup Instructions and Links. Those three "
            f"share the column's fixed width; anything else in there is "
            f"pinned to a width chosen for something it is not.")
    if set(right_panels) != {"Restore Defaults", "Update Status",
                             "Client Status", "Share Game Data",
                             "Settings", "Application Information"}:
        out.append(
            f"the Setup & Settings tab's right column holds {sorted(right_panels)}, "
            f"not Restore Defaults, Update Status and Client Status "
            f"beside Share Game Data, Settings and Application "
            f"Information. They are stacked so they share one width and "
            f"one x.")

    # The two bottom panels are held to ONE height, so the row they
    # make ends on a straight edge. The linking runs on an idle
    # callback the build never reaches, so it is called here -- it is
    # idempotent, and calling it is what makes the reading mean
    # anything.
    tab.link_bottom_heights()
    heights = {name: int(panels_in(columns)[name].cget("height"))
               for name in ("Links", "Application Information")
               if name in panels_in(columns)}
    if len(heights) == 2 and len(set(heights.values())) != 1:
        out.append(
            f"Links and Application Information are {heights} tall. They "
            f"sit on one row and are pinned to the taller of the two, so "
            f"a mismatch is a `_link_heights` that no longer runs -- and "
            f"a ragged bottom edge is the only symptom.")

    text = None
    for widget in _descendants(tab.get_frame()):
        if (widget.winfo_class() == "Text"
                and str(widget.cget("wrap")) == "word"):
            text = widget
    if text is not None:
        lines = len(INSTRUCTIONS.splitlines())
        if int(text.cget("height")) != lines:
            out.append(
                f"the instructions are {lines} lines and their Text asks "
                f"for {text.cget('height')}. The panel is meant to end "
                f"where the text does -- a taller one leaves dead space "
                f"and a shorter one hides a line behind a scrollbar.")
    return out


def _share_panel_lines_up(tab):
    """Update Status, Client Status and Share Game Data share one row
    and one height, and each keeps its width whatever it shows.

    Share Game Data is `SHARE_PANEL_WIDTH` and Update Status its
    reserved readings' width (`size_status_row`); Client Status takes
    the rest. A failed update check's error is the widest thing Update
    Status can hold, and left unwrapped it widens the panel: the grid's
    `minsize` is a floor. So the check sets one first, and then every
    reading the value column is reserved for. Mapped at alpha 0 at the
    default window size, like `_the_checklist_fits_its_window`.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.scaling import px, WINDOW_H, WINDOW_W
    from ui.tabs.setup_tab import SHARE_PANEL_WIDTH
    from ui.update_check import RESERVED_READINGS, version_name

    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    updates = tab.update_status
    verdict = updates.verdict
    saved = (verdict.cget("text"), updates.latest_label.cget("text"),
             updates.checked_label.cget("text"))
    out = []
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Setup & Settings")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
        root.deiconify()
        root.update_idletasks()
        verdict.configure(text=(
            "Check failed: Network: [WinError 10060] A connection attempt "
            "failed because the connected party did not properly respond "
            "after a period of time"))
        tab.size_status_row()
        root.update_idletasks()
    except tk.TclError as e:
        return [f"Setup & Settings could not be laid out for measuring: {e}"]
    try:
        status, share = updates.panel, tab._share_panel
        client = tab._client_panel
        if share.winfo_width() != px(SHARE_PANEL_WIDTH):
            out.append(
                f"Share Game Data is {share.winfo_width()}px wide, not "
                f"`SHARE_PANEL_WIDTH`'s {px(SHARE_PANEL_WIDTH)}px: its "
                f"note asks for more than the panel's width leaves it.")
        heights = {p.cget("text"): p.winfo_height()
                   for p in (status, client, share)}
        if len(set(heights.values())) != 1:
            out.append(
                f"The row's panels are {heights} tall. They share a row "
                f"and are meant to share its height.")
        if status.winfo_width() != status.winfo_reqwidth():
            out.append(
                f"Update Status is {status.winfo_width()}px wide where its "
                f"content asks {status.winfo_reqwidth()}px: it is sized to "
                f"its readings, and Client Status takes the rest.")
        # Every reading the value column is reserved for leaves the
        # panel the width it has.
        width = status.winfo_reqwidth()
        current = version_name(updates.current)
        for latest, checked in (
                [(f"{current} (up to date)", "Never")]
                + [("", text) for text in RESERVED_READINGS]):
            updates.latest_label.configure(text=latest)
            updates.checked_label.configure(text=checked)
            root.update_idletasks()
            if status.winfo_reqwidth() != width:
                out.append(
                    f"Update Status asks {status.winfo_reqwidth()}px "
                    f"showing {latest or checked!r}, not the {width}px it "
                    f"is reserved: `RESERVED_READINGS` is meant to hold "
                    f"every reading it shows.")
        # A long path wraps after its `/`s inside the panel, and Client
        # Status never sets the row's height or width.
        before = client.winfo_width()
        saved_path = tab._client_path_text
        tab._client_path_text = ("C:/Program Files (x86)/A Long Library "
                                 "Folder/Smilegate/Games/ChaosZeroNightmare")
        tab._fit_client_path()
        tab._show_client_path()
        root.update_idletasks()
        if tab._client_path_room <= 1:
            out.append("Client Status' path has no room measured, so the "
                       "wrap below was never exercised.")
        if client.winfo_width() != before:
            out.append(
                f"A long client path widens Client Status from {before}px "
                f"to {client.winfo_width()}px. `views.setup.wrap_path` breaks it "
                f"after each `/` to fit.")
        tallest = max(status.winfo_reqheight(), share.winfo_reqheight())
        if client.winfo_reqheight() > tallest:
            out.append(
                f"Client Status asks {client.winfo_reqheight()}px with a "
                f"long path, taller than the row's {tallest}px: it would "
                f"make Share Game Data taller too.")
        tab._client_path_text = saved_path
        tab._show_client_path()
        edge = root.winfo_rootx() + root.winfo_width()
        over = share.winfo_rootx() + share.winfo_width() - edge
        if over > 0:
            out.append(f"Share Game Data runs {over}px past the right "
                       f"edge of a default-sized window.")
    finally:
        verdict.configure(text=saved[0])
        updates.latest_label.configure(text=saved[1])
        updates.checked_label.configure(text=saved[2])
        root.withdraw()
    out.extend(_share_status_colours(tab))
    return out


def _certificate_note_crosses_the_divide(tab):
    """Delete Certificate sits at the right end of the button row, its
    right edge on the panels' above it, and its note starts across the
    divide at the head of the right column, centred on the row.

    The note's place is `align_columns`' to set, and without it the
    note sits a few pixels off the row -- close enough to pass for
    placed. A note no longer trimmed to its lines would push Setup
    Instructions down through the column alignment, so its height is
    held under the row's plus a pixel.
    `DANGER:` carries the tip saying what the danger needs. Mapped at
    alpha 0 at the default window size, like `_share_panel_lines_up`.

    Returns a list of complaints.
    """
    import tkinter as tk
    from ui.scaling import px, WINDOW_H, WINDOW_W
    from views.setup import CERT_DANGER_TIP, CERT_DELETE

    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    out = []
    try:
        root.attributes("-alpha", 0.0)
        if str(tab.frame) not in notebook.tabs():
            notebook.add(tab.frame, text="Setup & Settings")
        notebook.pack(fill=tk.BOTH, expand=True)
        notebook.select(tab.frame)
        root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
        root.deiconify()
        root.update_idletasks()
        tab.align_columns()
        root.update_idletasks()
    except tk.TclError as e:
        return [f"Setup & Settings could not be laid out for measuring: {e}"]
    try:
        row, note = tab._cert_row, tab._cert_note
        delete = next(w for w in row.winfo_children()
                      if str(w.cget("text")) == CERT_DELETE)
        status = next(w for w in _descendants(tab.get_frame())
                      if w.winfo_class() == "TLabelframe"
                      and str(w.cget("text")) == "Setup Status")
        right = delete.winfo_rootx() + delete.winfo_width()
        if right != status.winfo_rootx() + status.winfo_width():
            out.append(f"Delete Certificate ends at x={right}, not on "
                       f"Setup Status' right edge at x="
                       f"{status.winfo_rootx() + status.winfo_width()}: it "
                       f"is packed to the row's right end.")
        middles = [w.winfo_rooty() + w.winfo_height() // 2
                   for w in (note, row)]
        if abs(middles[0] - middles[1]) > 1:
            out.append(f"Delete Certificate's note is centred at y="
                       f"{middles[0]} and its button row at y={middles[1]}: "
                       f"`align_columns` centres the one on the other.")
        if note.winfo_height() > row.winfo_height() + px(1):
            out.append(f"Delete Certificate's note is {note.winfo_height()}"
                       f"px tall against the row's {row.winfo_height()}: "
                       f"untrimmed, it reaches down the right column and "
                       f"the column alignment pushes Setup Instructions "
                       f"down with it.")
        gap = note.winfo_rootx() - right
        if not 0 <= gap <= px(8):
            out.append(f"Delete Certificate's note starts {gap}px right of "
                       f"the button, not just across the divide.")
    finally:
        root.withdraw()
    if "between you and the internet" not in CERT_DANGER_TIP:
        out.append("DANGER:'s tip no longer says the key is only a danger "
                   "to someone who can also get between the user and the "
                   "internet.")
    return out


def _share_status_colours(tab):
    """Share Game Data's line is yellow while the account holds facts
    the program does not ship, and green once it holds none.

    Driven through the panel's own reading of the files -- a temp
    folder standing in for the program's, and the loaded snapshot set
    aside -- so what is checked is what the panel does, not a copy of
    it. Returns a list of complaints.
    """
    import json as _json
    import shared_facts as sf

    context, optimizer = tab.context, tab.context.optimizer
    saved = (context.program_dir, context.shared_facts,
             getattr(optimizer, "raw_data", None))
    work = Path(tempfile.mkdtemp())
    out = []
    try:
        (work / "settings").mkdir()
        (work / "snapshots").mkdir()
        # One Sortie season's field, read on the Global server.
        field = {"players": 19552, "top_score": 65084, "read_at": 1790262663}
        (work / "snapshots" / "memory_fragments_20260101_000000.json"
         ).write_text(_json.dumps({
             "detected_region": "global", "chaos_assault_rankings": {
                 "assault_1_s7": {"readings": [dict(
                     field, total_count=field["players"], rank=739,
                     score=45512, region="global")]}}}),
                      encoding="utf-8")
        context.program_dir = work
        optimizer.raw_data = None
        held = sf.clean({sf.SORTIE: {"global": {"assault_1_s7": field}}})
        for shipped, colour, words in (
                (sf.empty(), "yellow", "1 fact"),
                (held, "green", "")):
            context.shared_facts = shipped
            tab._check_share()
            text = str(tab._share_status.cget("text"))
            got = str(tab._share_status.cget("foreground")).lower()
            if got != tab.colors[colour].lower() or words not in text:
                out.append(
                    f"with {'nothing' if colour == 'yellow' else 'it'} "
                    f"shipped, an account holding one Sortie season "
                    f"reads {text!r} in {got}, not {colour}"
                    f"{' naming ' + repr(words) if words else ''}.")
            # The row takes the taller panel, and Update Status
            # stretched moves its own bottom gap: Share Game Data has
            # to fit inside it, in either colour, at the note's width
            # in a default-sized window.
            tab.frame.update_idletasks()
            share = tab._share_panel.winfo_reqheight()
            status = tab.update_status.panel.winfo_reqheight()
            if share > status:
                out.append(
                    f"Share Game Data asks for {share}px with its {colour} "
                    f"line, taller than Update Status' {status}: the row "
                    f"stretches Update Status and its bottom gap grows by "
                    f"the difference. Shorten `SHARE_NOTE` or its trim.")
    finally:
        context.program_dir, context.shared_facts, optimizer.raw_data = saved
        shutil.rmtree(work, ignore_errors=True)
    return out


def _descendants(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _descendants(child)


def _materials_figures_fit(tab):
    """No figures block may draw past the frame it is pinned inside.

    A block is a frame fixed to the pixel with its propagation off, so
    a column that lands too far right is CLIPPED rather than making the
    frame wider -- and a clipped figure looks like a shorter one, which
    is not a state the eye can tell apart from the truth.

    Two things push a column right, and both are silent. A stop exactly
    one reservation past the one before it leaves no room for the tab
    that reaches it, so Tk starts the text a tab floor further along
    and the overshoot ACCUMULATES across a row of columns. And a value
    wider than the reservation -- a five-digit total against four
    digits of column -- takes the same path on its own.

    Simulated from the fonts rather than measured off the screen: the
    pen starts at zero, each field is right-aligned to its stop unless
    that would put it less than a tab floor past the field before it.

    A value is measured at the WIDER of what it draws and what its
    column reserves, so the structural case is caught with no snapshot
    loaded -- every figure reads `-` before one arrives, and a row of
    dashes fits inside a layout that a row of `400%` would not.
    Returns a list of complaints.
    """
    from tkinter import font as tkfont
    from ui.tabs.materials_tab import (
        COLUMN_SEP, MaterialsTab, STAT_FONT, _tab_floor)

    out = []
    stat = tkfont.Font(font=STAT_FONT)
    floor = _tab_floor()
    reserved = MaterialsTab._value_column_px()
    blocks = [(key, row[0]) for key, row in tab.material_stats.items()]
    blocks += [(("advanced", index), figures)
               for index, (figures, _ids) in tab.advanced_stats.items()]
    if getattr(tab, "gacha_figures", None) is not None:
        blocks.append((("gacha",), tab.gacha_figures))

    for key, text in blocks:
        width = int(text.master.cget("width"))
        stops = [int(x) for x in text.cget("tabs") if str(x).isdigit()]
        for line in text.get("2.0", "end-1c").splitlines():
            pen = 0
            for index, field in enumerate(line.split(COLUMN_SEP)[1:]):
                span = stat.measure(field)
                if index:
                    span = max(span, reserved)
                stop = stops[index] if index < len(stops) else width
                pen = max(stop - span, pen + floor) + span
            if pen > width:
                out.append(
                    f"{key} draws {line.strip()!r} out to {pen}px inside a "
                    f"{width}px block, so its last column is clipped by "
                    f"{pen - width}px. Either a stop sits less than a tab "
                    f"floor past the one before it, or a figure is wider "
                    f"than the column reserved for it -- a fixed-width "
                    f"holder cannot grow to take either.")
    return out


def _gacha_history_draws_its_rows(tab):
    """The Stats & Gacha History tab draws what its folder holds, by
    rarity.

    Built against a history of its own, never the maintainer's: the tab
    reads through `_folder`, which is pointed at a temp folder here. A
    unit nobody knows the rarity of must be drawn LOUDLY -- every pity
    after it rests on it -- and the `5-star only` filter must show
    nothing else.

    Returns a list of complaints.
    """
    import json as _json
    import time as _time
    from datetime import datetime as _datetime
    from tkinter import ttk
    import gacha_history as gh
    from ui.tabs.gacha_history_tab import TREE_STYLE
    from views.gacha_history import (
        BEHIND_NOTE,
        BEHIND_TAG,
        FILTERS,
        URGENT_NOTE,
        URGENT_TAG,
    )

    out = []
    banner = "gacha_pickup_combatant_990002"
    partner_banner = "gacha_pickup_supporter_990021"
    five, four, three, nobody = 990002, 990011, 990021, 990099
    record = {"id": "1", "gacha_id": banner, "createAt": "1000",
              "reward": _json.dumps([three, four, five, nobody])}
    partner_record = {"id": "2", "gacha_id": partner_banner,
                      "createAt": "1000", "reward": _json.dumps([three])}
    # A Card Skin Pack's pull of one of each rarity, off the shipped
    # skins; its row stands last in the Banners list.
    from game_data import from_client
    by_rarity = {skin[1]: res_id for res_id, skin
                 in sorted(from_client.CARD_SKINS.items())}
    skin_record = {"id": "91", "createAt": "1000", "count": 3,
                   "card_skin_package_id": next(iter(
                       from_client.CARD_SKIN_PACKS)),
                   "reward": _json.dumps([by_rarity["COMMON"],
                                          by_rarity["RARE"],
                                          by_rarity["SUPER_RARE"]]),
                   "dup": "[0,0,0]"}
    rates = {"pools": {"ssr_rate_up_success_pool_ids":
                       ["pickup_c_1_rateup_ssr_c_%d" % five],
                       "sr_combatant_pool_ids":
                       ["pickup_c_1_sr_c_%d" % four],
                       "r_pool_ids": ["general_r_s_%d" % three]}}
    now = _time.time()

    def days_ago(days):
        # Local time, as the addon stamps a read.
        return _datetime.fromtimestamp(now - days * 86400).isoformat(
            timespec="seconds")

    def pity(pool):
        return {"res_id": "gacha_pity_" + pool, "pity_ssr_count": 1,
                "createAt": "1", "updateAt": str(int(now))}

    work = Path(tempfile.mkdtemp())
    try:
        folder = gh.folder_in(work)
        folder.mkdir(parents=True)
        (folder / gh.CAPTURED).write_text(_json.dumps({
            "kind": gh.STORE_KIND, "records": [record, partner_record],
            "rates": {banner: rates},
            # The game counted a pull after the newest record held on
            # both banners: behind, and each must say so -- urgently
            # where the records were last read longer ago than the
            # pulls it is missing can safely wait.
            "pity": {"gacha_pity_pickup_combatant":
                     pity("pickup_combatant"),
                     "gacha_pity_pickup_supporter":
                     pity("pickup_supporter")},
            "read": {banner: days_ago(gh.URGENT_AFTER_DAYS + 1),
                     partner_banner: days_ago(1)},
            "skin_records": [skin_record], "skin_read": days_ago(1)}),
            encoding="utf-8")
        tab._folder = lambda: folder
        tab.refresh()
        rows = tab.summary_tree.get_children()
        want = {"pickup_combatant": (URGENT_TAG, tab.urgent_label,
                                     URGENT_NOTE),
                "pickup_supporter": (BEHIND_TAG, tab.behind_label,
                                     BEHIND_NOTE)}
        if sorted(rows[:-1]) != sorted(want) or rows[-1:] != (gh.SKIN_POOL,):
            out.append(f"the Gacha History's banner list holds {list(rows)} "
                       f"for a history of a Combatant and a Partner "
                       f"rate-up and a Card Skin Pack, the packs last")
        else:
            for row, (tag, label, note) in want.items():
                tags = tuple(tab.summary_tree.item(row)["tags"])
                if tags != (tag,) or label.cget("text") != note \
                        or label not in label.master.pack_slaves():
                    out.append(
                        f"{row}, behind and last read "
                        f"{'over' if tag == URGENT_TAG else 'under'} "
                        f"{gh.URGENT_AFTER_DAYS} days ago, is drawn with "
                        f"tags {tags} and the status line "
                        f"{label.cget('text')!r}. The row's colour and "
                        f"its line are the only sign that its records "
                        f"need reading again before the game forgets them.")
        # A selected row keeps its tag's colour. The shared list style
        # maps `selected` to a foreground of its own, which outranks any
        # tag, so this tab's style must answer for `selected` itself.
        style = ttk.Style()
        saved = style.map("Treeview", "foreground")
        style.map("Treeview", foreground=[("selected", "#010203")])
        try:
            chosen = str(style.lookup(TREE_STYLE, "foreground",
                                      ["selected"]))
        finally:
            style.map("Treeview", foreground=saved)
        if chosen.lower() == "#010203":
            out.append(
                f"{TREE_STYLE} takes its selected-row foreground from "
                f"the shared Treeview style, so a selected row drops its "
                f"rarity or warning colour. Its own empty foreground map "
                f"is what stops that, and looks like a no-op.")
        out.extend(_gacha_overall_fits(tab, gh))
        out.extend(_no_inset_labels_hug_their_text(tab))
        pulls = [tab.pulls_tree.item(i) for i in tab.pulls_tree.get_children()]
        tags = [tuple(p["tags"]) for p in pulls]
        if tags != [("stars_unknown",), ("stars_5",), ("stars_4",),
                    ("stars_3",)]:
            out.append(
                f"the pulls list draws tags {tags}, newest first. A unit "
                f"of unknown rarity has to stand out, not pass as a 3-star "
                f"-- which is how a new 5-star broke every pity after it.")
        # A unit's stars index the rarity table: 5 Mythic, 4 Legendary,
        # 3 Rare. Unknown takes a colour no rarity has, or it passes for
        # one of them.
        from game_data.constants import RARITY_COLORS
        for stars in (5, 4, 3):
            got = str(tab.pulls_tree.tag_configure(f"stars_{stars}",
                                                   "foreground"))
            if got.lower() != RARITY_COLORS[stars].lower():
                out.append(f"{stars}-star pulls are drawn in {got}, not the "
                           f"rarity table's {RARITY_COLORS[stars]}")
        unknown = str(tab.pulls_tree.tag_configure("stars_unknown",
                                                   "foreground")).lower()
        if unknown in {c.lower() for c in RARITY_COLORS.values()}:
            out.append(f"pulls of unknown rarity are drawn in {unknown}, a "
                       f"rarity's own colour -- they read as that rarity")
        tab.filter_var.set(FILTERS[-1][0])
        tab._fill_pulls()
        shown = [tab.pulls_tree.item(i)["tags"][0]
                 for i in tab.pulls_tree.get_children()]
        if shown != ["stars_5"]:
            out.append(f"the 5-star-only filter shows {shown}; it "
                       f"must show the 5-stars and nothing else")
    finally:
        tab.filter_var.set(FILTERS[0][0])
        shutil.rmtree(work, ignore_errors=True)
    return out


def _no_inset_labels_hug_their_text(tab):
    """The status lines and the labelwidget titles ask for their text's
    width and no more.

    Both styles replace `TLabel`'s layout, whose 1px border and 1px
    padding sit the text 2px in on every side. A refused layout is
    silent -- the dotted style falls back to `TLabel`'s -- and then the
    status lines sit 2px off the window's edge and every such title 2px
    right of its column's others. Only the size can tell.

    Returns a list of complaints.
    """
    from tkinter import font as tkfont, ttk
    from ui.scaling import px
    from ui.utils.panel_title import panel_title_style

    out = []
    text = "Wide enough to measure"
    title = ttk.Label(tab.frame, text=text, style=panel_title_style())
    try:
        labels = [(tab.status_label, 2 * px(2)), (title, 0)]
        for label, vertical in labels:
            saved = label.cget("text")
            label.configure(text=text)
            label.update_idletasks()
            face = label.cget("font") or ttk.Style().lookup(
                label.cget("style"), "font") or "TkDefaultFont"
            face = tkfont.nametofont(face) if isinstance(face, str) \
                and face in tkfont.names() else tkfont.Font(font=face)
            want = (face.measure(text),
                    face.metrics("linespace") + vertical)
            got = (label.winfo_reqwidth(), label.winfo_reqheight())
            label.configure(text=saved)
            if got != want:
                out.append(
                    f"a {label.cget('style')} label asks for {got[0]}x"
                    f"{got[1]} where its text and the style's own inset "
                    f"take {want[0]}x{want[1]}. A refused layout falls "
                    f"back to TLabel's, which sets the text 2px in on "
                    f"every side.")
    finally:
        title.destroy()
    return out


def _sheet_complaints(label, text, holder, clip_from=None):
    """(complaints, the lines set as headings) for one Stats & Gacha
    History sheet as it is written.

    A sheet is a Text in a holder sized in pixels, with tab stops
    measured from its rows, and three things fail it without a word: a
    field reaching its next stop, where Tk falls through to a tab
    spacing of its own; a holder narrower than a line, which clips the
    line's end; and one shorter than the lines, which clips the last
    rows. A field starting at `clip_from` or past it may run past the
    holder: that part of the sheet is clipped by design.

    Every line carries exactly one pitch tag -- the first line the one
    that charges nothing above it, a heading its own, every other row
    the row's: the audit reads the gaps by those tags.
    """
    import tkinter.font as tkfont
    from ui.tabs.gacha_history_tab import (
        BOLD_TAG, HEADING_FONT, HEADING_TAG, ROW_TAG, TOP_TAG)

    out, headings = [], []
    normal = tkfont.nametofont("TkDefaultFont")
    bold = tkfont.Font(font=HEADING_FONT)
    stops = [int(str(s)) for s in text.tk.splitlist(text.cget("tabs"))
             if str(s).isdigit()]
    count = int(text.index("end-1c").split(".")[0])
    width = int(holder.cget("width"))
    for n in range(1, count + 1):
        line = text.get(f"{n}.0", f"{n}.end")
        tags = text.tag_names(f"{n}.0")
        heading = BOLD_TAG in tags
        if heading:
            headings.append(line)
        pitch = [t for t in tags if t in (ROW_TAG, HEADING_TAG, TOP_TAG)]
        want = (TOP_TAG if n == 1 else HEADING_TAG if heading else ROW_TAG)
        if pitch != [want]:
            out.append(f"{label} line {n} {line!r} carries pitch tags "
                       f"{pitch}, not [{want!r}]: every line takes one, "
                       f"the first {TOP_TAG!r}.")
        fields = line.split("\t")
        # A line setting two sections side by side carries stops of its
        # own, on a tag of its own.
        own = [[int(str(v)) for v in text.tk.splitlist(text.tag_cget(t, "tabs"))
                if str(v).isdigit()] for t in tags
               if str(text.tag_cget(t, "tabs"))]
        starts = [0] + (own[0] if own else stops)
        at = 0
        for i, field in enumerate(fields):
            if i + 1 < len(fields) and i + 1 >= len(starts):
                out.append(f"{label} line {n} {line!r} has more fields "
                           f"than the sheet has stops, {stops}")
                break
            # Each field in the font its own text is in: a heading's note
            # is not bold.
            font = bold if BOLD_TAG in text.tag_names(f"{n}.{at}") else normal
            at += len(field) + 1
            end = starts[i] + font.measure(field)
            limit = starts[i + 1] if i + 1 < len(fields) else width
            if (i + 1 == len(fields) and clip_from is not None
                    and starts[i] >= clip_from):
                continue
            if end > limit:
                out.append(f"{label} line {n}: {field!r} ends at {end}px, "
                           f"past {limit}, the "
                           f"{'next stop' if i + 1 < len(fields) else 'holder'}"
                           f" -- clipped, or tabbed to where Tk chooses.")
    need = text.count("1.0", "end", "update", "ypixels")
    need = need[0] if isinstance(need, (tuple, list)) else need
    have = int(holder.cget("height"))
    if need > have:
        out.append(f"the {label} sheet's lines need {need}px and its "
                   f"holder is {have}: the last rows are clipped.")
    return out, headings


def _gacha_overall_fits(tab, gh):
    """The Overall Gacha Stats sheet shows all it holds, in two columns.

    The stops and the holder are worked out again on every fill, so the
    history is handed a streak of three different units here -- wider
    than anything the sheet held before it. `_sheet_complaints` says
    what a fill can get wrong.

    The Prism Module's records are a second column on the Combatant &
    Partner banners' first lines and the Card Skin Packs' on their last,
    starting its measured width short of the Banners list's, or past the
    first column's reserved record where that is further. Every
    section's columns have the room of `SET_NAMES` ties, each with units
    as wide as one of the longest combatant names, whatever they hold.

    A first-column record's ties sit beside it, as many as end short of
    the second column and the oldest first, `SET_NAMES` at least; forty
    are handed over here. A second-column record's are never cut, and
    run past the Banners list's width, clipped there by a holder no
    wider than that list: forty go to the Prism Module's fastest 5-star.
    A wider body widens the Banners list, and the sheet is laid out to
    it again.

    Returns a list of complaints.
    """
    import tkinter.font as tkfont
    from datetime import datetime
    from ui.scaling import px
    from ui.tabs.gacha_history_tab import (
        BESIDE_GAP,
        BESIDE_TAG,
        BOLD_TAG,
        HEADING_FONT,
        UNITS_TO_DATE,
    )
    from views.gacha_history import (
        OVERALL_TITLE,
        PRISM_ONLY,
        SKINS_ONLY,
        STREAK,
        WITH_PRISM,
        WITH_SKINS,
        WITHOUT_PRISM,
    )

    out = []
    pulls = [pull for pool in tab.history.ordered() for pull in pool.pulls]
    units = {pull.res_id: pull for pull in pulls}
    if len(units) < 3:
        return ["the Gacha History test history has too few units to "
                "build a three-unit streak from"]
    tab.history.overall.streak = [
        gh.Standout(3, list(units.values())[:3])]
    # More ties than the room holds, a day apart and handed over oldest
    # first, as the history lists them.
    day = 86400
    first = pulls[0]
    ties = [gh.Standout(1, [gh.Pull(res_id=first.res_id, at=1000 + i * day,
                                    number=i)]) for i in range(40)]
    tab.history.overall.fastest = ties
    tab.history.overall.prism_fastest = ties
    tab._fill_overall()
    text = tab.overall_text
    available = tab.summary_tree.master.winfo_reqwidth()
    if int(tab.overall_holder.cget("width")) > available:
        out.append(f"the {OVERALL_TITLE} sheet is "
                   f"{tab.overall_holder.cget('width')}px wide, past the "
                   f"Banners list's {available}: it widens their column "
                   f"and squeezes the pulls list.")
    streak = STREAK % gh.STREAK_PULLS
    last = int(text.index("end-1c").split(".")[0])
    lines = {n: text.get(f"{n}.0", f"{n}.end").split("\t")
             for n in range(1, last + 1)}
    sheet = [int(float(str(v))) for v in text.tk.splitlist(text.cget("tabs"))]

    def stops(n):
        """Line `n`'s field starts: its own stops where it has them."""
        tag = BESIDE_TAG % (n - 1)
        own = (text.tk.splitlist(text.tag_cget(tag, "tabs"))
               if tag in text.tag_names(f"{n}.0") else ())
        return [0] + ([int(float(str(v))) for v in own] if own else sheet)

    # The units' room: the longest combatant names, one to a tie.
    from game_data import CHARACTERS
    from ui.tabs.gacha_history_tab import SET_NAMES, WIDEST_DATE
    normal = tkfont.nametofont("TkDefaultFont")
    names = sorted({unit["name"] for unit in CHARACTERS.values()
                    if isinstance(unit, dict) and unit.get("name")},
                   key=normal.measure, reverse=True)[:SET_NAMES]
    # The second column: the Prism Module's four lines from the first,
    # the Card Skin Packs' four ending on the last, every one of them
    # starting at one stop: its width short of the room, or past the
    # first column's last reserved date where that is further.
    want = tab._banners_width() - tab._right_width()
    if len(sheet) > 2 * SET_NAMES:
        held = sheet[2 * SET_NAMES] + normal.measure(WIDEST_DATE)
        want = max(want, held + px(BESIDE_GAP))
    else:
        out.append(f"the {OVERALL_TITLE} sheet has {len(sheet)} stops: "
                   f"the room of {SET_NAMES} ties takes "
                   f"{2 * SET_NAMES + 1}.")
    starts = {}
    for n, fields in lines.items():
        for name in (PRISM_ONLY, SKINS_ONLY):
            if name in fields[1:]:
                starts[name] = (n, stops(n)[fields.index(name)])
    if lines[last].count(streak) != 2 \
            or starts.get(PRISM_ONLY, (0,))[0] != 1 \
            or starts.get(SKINS_ONLY, (0,))[0] != last - 3:
        out.append(f"the {OVERALL_TITLE} sheet's second column starts its "
                   f"{PRISM_ONLY} records on line "
                   f"{starts.get(PRISM_ONLY, (None,))[0]} and its "
                   f"{SKINS_ONLY} records on line "
                   f"{starts.get(SKINS_ONLY, (None,))[0]} of {last}: the "
                   f"Prism Module's on the first line, the Card Skin Packs' "
                   f"ending on the last, {streak!r} on both.")
    column = {at for _n, at in starts.values()}
    if column != {want}:
        out.append(f"the {OVERALL_TITLE} sheet's second column starts at "
                   f"{sorted(column)}px, not {want}: its measured width "
                   f"short of the Banners list's, or past the first "
                   f"column's reserved ties.")
    second = min(column) if column else available
    # Every first-column line ends BESIDE_GAP short of the second
    # column, the forty-tie line included, and that line keeps its
    # oldest ties.
    bold = tkfont.Font(font=HEADING_FONT)
    for n, fields in lines.items():
        starts_n = stops(n)
        own = [i for i, at in enumerate(starts_n[:len(fields)])
               if at < second]
        i = own[-1]
        at = len("\t".join(fields[:i])) + (1 if i else 0)
        font = bold if BOLD_TAG in text.tag_names(f"{n}.{at}") else normal
        end = starts_n[i] + font.measure(fields[i])
        if end + px(BESIDE_GAP) > second:
            out.append(f"the {OVERALL_TITLE} sheet's line {n} ends its first "
                       f"column at {end}px, under the second column at "
                       f"{second}: its ties are cut to end "
                       f"{px(BESIDE_GAP)} short of it.")
    row = [f for f, at in zip(lines[5], stops(5), strict=True) if at < second]
    dates = row[3::2]
    oldest = [datetime.fromtimestamp(1000 + i * day).strftime("%Y-%m-%d")
              for i in range(40)]
    # One more pair would have run under the second column: the pair's
    # units and date at the sheet's gaps past the last date shown.
    from ui.tabs.gacha_history_tab import TIE_TO_TIE
    last_date = stops(5)[len(row) - 1] + normal.measure(row[-1])
    more = (last_date + px(TIE_TO_TIE) + normal.measure(row[2])
            + px(UNITS_TO_DATE) + normal.measure(row[-1]))
    if len(dates) < SET_NAMES or dates != oldest[:len(dates)] \
            or more + px(BESIDE_GAP) <= second:
        out.append(f"forty tied fastest 5-stars show the dates {dates}: "
                   f"as many as fit, {SET_NAMES} at least, oldest first "
                   f"from {oldest[0]}.")
    prism = [f for f, at in zip(lines[2], stops(2), strict=True) if at >= second]
    if len(prism[3::2]) != 40:
        out.append(f"forty tied {PRISM_ONLY} fastest 5-stars show "
                   f"{len(prism[3::2])} dates: the second column's ties are "
                   f"never cut, the room clipping them.")
    if int(tab.overall_holder.cget("width")) != available:
        out.append(f"the {OVERALL_TITLE} sheet's holder is "
                   f"{tab.overall_holder.cget('width')}px with forty ties "
                   f"past the room: as wide as the Banners list, "
                   f"{available}, clipping them there.")
    # A wider body widens the Banners list, and the sheet follows: a
    # holder left at the old width clips the second column short of the
    # Pulls list.
    # No event loop runs here to report the body's width, so the handler
    # is handed one, wider than the window's, and the list put back.
    from types import SimpleNamespace
    body, last_column = tab._body_width, tab.summary_tree["columns"][-1]
    kept = tab.summary_tree.column(last_column, "width")
    widths = []
    for width in (px(2000), px(2120)):
        tab._share_excess(SimpleNamespace(width=width))
        widths.append((tab._banners_width(),
                       int(tab.overall_holder.cget("width"))))
    (before, _), (after, held_width) = widths
    if after <= before or held_width != after:
        out.append(f"a body {px(120)}px wider leaves the Banners list "
                   f"{before} -> {after}px and the {OVERALL_TITLE} "
                   f"sheet's holder {held_width}: it is laid out to the "
                   f"list's new width.")
    # So wide, the second column stands its measured width short of the
    # list rather than right past the first column.
    fields = text.get("1.0", "1.end").split("\t")
    wide_want = after - tab._right_width()
    wide_at = (stops(1)[fields.index(PRISM_ONLY)]
               if PRISM_ONLY in fields else None)
    if wide_at != wide_want:
        out.append(f"with the Banners list {after}px wide, the "
                   f"{OVERALL_TITLE} sheet's second column starts at "
                   f"{wide_at}px, not {wide_want}: its measured width "
                   f"short of the Banners list's.")
    tab._body_width = body
    tab.summary_tree.column(last_column, width=kept)
    tab.summary_tree.configure(height=tab.summary_tree.cget("height"))
    tab._fill_overall()
    tab._size_standings()
    # The units columns' room: each tie's units hold one of the longest
    # names and their gap, in each column -- the first column's on the
    # sheet's stops, the second's on the forty-tie line's own.
    right = [i for i, at in enumerate(stops(2)) if at >= second]
    for label, at, first_units in (
            ("first", [0] + sheet, 2),
            ("second", stops(2), (right[0] if right else 0) + 2)):
        for k, name in enumerate(names):
            units_at = first_units + 2 * k
            room = normal.measure(name) + px(UNITS_TO_DATE)
            got = (at[units_at + 1] - at[units_at]
                   if units_at + 1 < len(at) else None)
            if got is None or got < room:
                out.append(f"the {OVERALL_TITLE} sheet's {label} column's "
                           f"tie {k + 1} has units {got}px to their date: "
                           f"the room of {name!r}, {room}.")
    problems, headings = _sheet_complaints(OVERALL_TITLE, text,
                                           tab.overall_holder,
                                           clip_from=second)
    out.extend(problems)
    # The wider sections sit beside the first, on its heading's line,
    # and the Prism Module's heading on it too.
    if headings != ["\t".join((WITHOUT_PRISM, WITH_PRISM, WITH_SKINS,
                               PRISM_ONLY))]:
        out.append(f"the {OVERALL_TITLE} sheet's headings read {headings}")
    # The Pulls list's columns sit closer than the Banners list's, the
    # width that saves going to the Banners list and the sheet.
    from ui.tabs.gacha_history_tab import COLUMN_GAP, PULLS_COLUMN_GAP
    for tree, gap, name in ((tab.pulls_tree, PULLS_COLUMN_GAP, "Pulls"),
                            (tab.summary_tree, COLUMN_GAP, "Banners")):
        spacers = {int(tree.column(c, "width")) for c in tree["columns"]
                   if str(c).startswith("gap")}
        if spacers != {px(gap)}:
            out.append(f"the {name} list's columns are {sorted(spacers)}px "
                       f"apart, not {px(gap)}.")
    # The spacing audit finds this panel by its exact title and these
    # rows by their words. A rename the registry does not follow leaves
    # those rows reading nothing, and only an audit would say so.
    from ui import spacing_registry as registry
    title = str(tab.overall_holder.master.cget("text"))
    if title != registry.GACHA_OVERALL_TITLE:
        out.append(f"the spacing registry looks for a panel titled "
                   f"{registry.GACHA_OVERALL_TITLE!r}; the tab's is "
                   f"{title!r}. Update `GACHA_OVERALL_TITLE`.")
    for needle in registry.GACHA_FIGURE_ROWS:
        if not text.search(needle, "1.0", "end"):
            out.append(f"the spacing registry reads the {OVERALL_TITLE} "
                       f"row {needle.strip()!r}, which the sheet no longer "
                       f"has. Update `GACHA_RECORD_ROWS` or "
                       f"`GACHA_FIGURE_ROWS`.")
    fields = {f for fields_ in lines.values() for f in fields_}
    for head in registry.GACHA_SECTION_HEADS:
        if head not in fields:
            out.append(f"the spacing registry ends a {OVERALL_TITLE} "
                       f"record's fields at the heading {head!r}, which the "
                       f"sheet no longer has. Update `GACHA_SECTION_HEADS`.")
    # The tab's help text, found by its opening words the same way.
    from ui import spacing_audit as sa
    if sa.find_descendant_text(tab.frame, registry.GACHA_HELP_PREFIX) is None:
        out.append(f"the spacing registry finds the tab's help text by "
                   f"{registry.GACHA_HELP_PREFIX!r}, which it no longer "
                   f"starts with. Update `GACHA_HELP_PREFIX`.")
    # A unit that came more than once is named once and counted, in the
    # order the units first came.
    from views.gacha_history import _units
    a, b = list(units.values())[:2]
    got = _units([a, b, a])
    want = "%s x2, %s" % (gh.unit_name(a.res_id), gh.unit_name(b.res_id))
    if got != want:
        out.append(f"a streak of A, B, A names its units {got!r}, not "
                   f"{want!r}")
    tab.refresh()
    return out


# Seasons enough for every standings list to scroll, the Offensive's and
# the Sortie's across the whole window included.
STANDINGS_SEASONS = 24


def _standings(seasons):
    """A snapshot's standings: `seasons` of the Sortie, the Great Rift
    and the Full-Scale Offensive, the newest Great Rift season's second
    half still running with its division tops read. The account stands
    in Diamond II in every half."""
    def rift(season, half):
        rank_id = "disaster_s%02d_rank_best_%d_24" % (season, half)
        running = (season, half) == (seasons, 2)
        return {"rank": 2481, "best_score": 1115731, "rank_id": rank_id,
                "last_rank": 0 if running else 2500,
                "last_rank_id": None if running else rank_id}
    live = "disaster_s%02d" % seasons
    return {
        "chaos_assault_rankings": {
            "assault_1_s%d" % s: {"readings": [{
                "tab": "ongoing" if s == seasons else "complete",
                "total_count": 24684, "rank": 1914, "score": 42343,
                "top_score": 66265, "read_at": s}]}
            for s in range(1, seasons + 1)},
        "disaster_boss_rank_entities": {
            "disaster_s%02d" % s: {"disaster_s%02d_rank_%02d" % (s, h):
                                   rift(s, h) for h in (1, 2)}
            for s in range(1, seasons + 1)},
        "disaster_boss_rank_tops": {live: {live + "_rank_02": {
            "%s_rank_best_2_%d" % (live, n): [
                {"rank": rank, "best_score": score, "read_at": 1}]
            for n, rank, score in ((30, 1, 1635631), (25, 941, 1219348),
                                   (5, 35368, 416283))}}},
        "remnants_rankings": {
            "remnants_boss_penalty_%03d" % s: {
                "stages": {"a": 1130418, "b": 1060877, "c": 1255815},
                "readings": [{"rank": 441, "rank_percent": 0.83,
                              "read_at": s}]}
            for s in range(1, seasons + 1)},
    }


def _standings_lists_fit(tab):
    """The standings lists show every season read, newest first, and fit
    the room under the gacha sheet in the default window.

    The Great Rift's list has the Banners list's width. The Offensive's
    and the Sortie's sit at the window's foot, their tops level, and
    share their room so that each shows as many seasons as the other:
    under the banners while both fit there whole, else across the whole
    window, the pulls list then ending above them. Each is as wide as its
    seasons up to its room. Handed more seasons than that room holds, a
    list must stop at its edge and scroll the rest, the newest in view:
    one that grows past it widens the column and takes the difference
    from the pulls list, and one cut off anywhere simply stops drawing.
    Measured at the worst the tab gets -- the gacha sheet at its widest,
    every banner family listed, every list scrolling, and the warning
    lines the test history raises showing -- mapped at alpha 0 like
    `_the_checklist_fits_its_window`, and written AFTER mapping, as the
    tab's first show writes them.

    **A mapped Treeview asks for a new size only on `configure`, never
    on a column's new width**, so a list written while mapped has to
    configure itself after its widths or keep its old size. The lists
    are written here twice while mapped, the row names' widest changing
    between the two, and every list's size is held to its columns'.

    The spacing audit finds these panels by their exact titles, which
    their labelwidgets hold.

    Returns a list of complaints.
    """
    import tkinter as tk
    import gacha_history as gh
    import stats_history as sh
    from ui import spacing_audit as sa
    from ui import spacing_registry as registry
    from ui.scaling import px, WINDOW_H, WINDOW_W
    from ui.tabs.gacha_history_tab import BANNER_ROWS, STANDINGS_COLUMN_GAP
    from views.gacha_history import (
        NO_VALUE,
        OFFENSIVE_TITLE,
        RIFT_TITLE,
        SORTIE_TITLE,
    )

    out = []
    lists = ((SORTIE_TITLE, tab.sortie_list, sh.sortie_table,
              registry.GACHA_SORTIE_TITLE),
             (RIFT_TITLE, tab.rift_list, sh.rift_table,
              registry.GACHA_RIFT_TITLE),
             (OFFENSIVE_TITLE, tab.offensive_list, sh.offensive_table,
              registry.GACHA_OFFENSIVE_TITLE))
    optimizer = tab.optimizer
    saved = getattr(optimizer, "raw_data", None), tab.stats
    families = len(tab._shown_pools())
    history = tab.history
    fastest = history.overall.fastest if history is not None else None
    root = tab.frame.winfo_toplevel()
    notebook = tab.frame.master
    before = notebook.select()
    added = str(tab.frame) not in notebook.tabs()

    def shown(parts):
        """(headings, [row name, cells...] per row) as the lists draw
        them, spacers left out."""
        data = parts.data
        seasons = [c for c in data["columns"]
                   if not str(c).startswith("gap")]
        heads = [str(data.heading(c)["text"]) for c in seasons]
        rows = [[str(parts.labels.item(a)["values"][0])]
                + [str(v) for v in data.item(b)["values"][::2]]
                for a, b in zip(parts.labels.get_children(),
                                data.get_children(), strict=True)]
        return heads, rows

    try:
        # Nothing read: one empty column, so the list reads as a table.
        optimizer.raw_data, tab.stats = {}, None
        tab._fill_standings()
        for title, parts, _table, _registered in lists:
            heads, rows = shown(parts)
            if heads != [NO_VALUE] or any(r[1:] != [NO_VALUE] for r in rows):
                out.append(f"the {title} list with nothing read shows "
                           f"{heads} over {rows}; one {NO_VALUE!r} column.")
        try:
            root.attributes("-alpha", 0.0)
            if added:
                notebook.add(tab.frame, text="Stats & Gacha History")
            notebook.pack(fill=tk.BOTH, expand=True)
            notebook.select(tab.frame)
            tab._show_banner_rows(len(gh.POOL_ORDER))
            root.geometry("%dx%d" % (px(WINDOW_W), px(WINDOW_H)))
            root.deiconify()
            root.update_idletasks()
        except tk.TclError as e:
            return out + [f"the Stats & Gacha History tab could not be laid "
                          f"out for measuring: {e}"]
        # The window's spare width is the two lists' to share, half each,
        # in their last columns. The body's <Configure> delivers it in the
        # app; `update` would too, but it also runs every pending `after`
        # -- the Capture tab's prerequisite check among them, which
        # writes into the log a later check reads line by line -- so the
        # handler is handed the body's width directly.
        body = tab.summary_tree.master.master
        tab._share_excess(SimpleNamespace(width=body.winfo_width()))
        root.update_idletasks()
        (b_col, b_nat, _b), (p_col, p_nat, _p) = (
            tab._natural[str(tab.summary_tree)],
            tab._natural[str(tab.pulls_tree)])
        gained = (int(tab.summary_tree.column(b_col, "width")) - b_nat,
                  int(tab.pulls_tree.column(p_col, "width")) - p_nat)
        if gained[0] <= 0 or gained[1] != 0:
            out.append(f"in a default-sized window the Banners and Pulls "
                       f"lists' last columns gained {gained}px: the width "
                       f"both leave is the Banners list's, which the "
                       f"standings under it grow into.")
        # A resize, with the list mapped. The first share lands before
        # the list is, when Tk still follows its columns; after that a
        # Treeview asks for a new width only on `configure`, and its
        # stretching last column fills the old width back out.
        # A step inside the spare width, so none of it is clamped.
        step = min(px(20), gained[0])
        wide = tab.summary_tree.winfo_reqwidth()
        tab._share_excess(SimpleNamespace(width=body.winfo_width() - step))
        root.update_idletasks()
        if wide - tab.summary_tree.winfo_reqwidth() != step:
            out.append(f"{step}px off the window took "
                       f"{wide - tab.summary_tree.winfo_reqwidth()}px off "
                       f"the Banners list, not all of it: a mapped list "
                       f"keeps its size through a new column width. "
                       f"`_fit_banners`' `configure` is what makes it ask "
                       f"again.")
        tab._share_excess(SimpleNamespace(width=body.winfo_width()))
        root.update_idletasks()
        # With one column to show, every list is as narrow as it.
        tab._fill_standings()
        root.update_idletasks()
        for parts, title in ((tab.rift_list, RIFT_TITLE),
                             (tab.offensive_list, OFFENSIVE_TITLE),
                             (tab.sortie_list, SORTIE_TITLE)):
            if int(parts.holder.cget("width")) != tab._columns_width(
                    parts.data):
                out.append(f"with nothing read the {title} list's seasons "
                           f"are {parts.holder.cget('width')}px wide across "
                           f"{tab._columns_width(parts.data)}px of columns; "
                           f"it is as wide as its seasons up to its room.")
        # Fitting under the banners, the pair leaves the pulls list
        # whole, down to the window's foot.
        pulls = tab.pulls_frame
        foot = body.winfo_rooty() + body.winfo_height()
        if tab._wide or pulls.winfo_rooty() + pulls.winfo_height()                 < tab.pair.winfo_rooty():
            out.append(f"with nothing read the pulls list ends at "
                       f"{pulls.winfo_rooty() + pulls.winfo_height()}, "
                       f"above the {OFFENSIVE_TITLE} list at "
                       f"{tab.pair.winfo_rooty()}: while that list and the "
                       f"{SORTIE_TITLE} list fit under the banners, the "
                       f"pulls list runs to the window's foot.")
        # The gacha sheet at its widest: more ties than it holds.
        if history is not None and any(pool.pulls
                                       for pool in history.ordered()):
            first = next(pull for pool in history.ordered()
                         for pull in pool.pulls)
            history.overall.fastest = [
                gh.Standout(1, [gh.Pull(res_id=first.res_id,
                                        at=1000 + i * 86400, number=i)])
                for i in range(40)]
        raw = _standings(STANDINGS_SEASONS)
        optimizer.raw_data = raw
        tab._fill_overall()
        tab._fill_standings()
        root.update_idletasks()
        for title, parts, table, registered in lists:
            rows, columns = table(raw, None)
            heads, drawn = shown(parts)
            want = [[name] + [cells[n] or NO_VALUE for _h, cells in columns]
                    for n, name in enumerate(rows)]
            if heads != [h for h, _cells in columns] or drawn != want:
                out.append(f"the {title} list draws {heads} over {drawn}, "
                           f"not its table's {[h for h, _c in columns]} "
                           f"over {want}: every season, newest first.")
            for tree, what in ((parts.labels, "row names"),
                               (parts.data, "seasons")):
                need = tab._columns_width(tree)
                if tree.winfo_reqwidth() != need:
                    out.append(
                        f"the {title} list's {what} ask for "
                        f"{tree.winfo_reqwidth()}px across columns of "
                        f"{need}px, written while mapped. A mapped "
                        f"Treeview re-asks only on `configure`; the "
                        f"`configure(height=...)` after the widths is "
                        f"what does it, and looks redundant.")
            if sa.find_labelframe(tab.frame, registered) is not parts.frame:
                out.append(f"the spacing registry looks for a panel titled "
                           f"{registered!r} and does not find the {title} "
                           f"list's.")
        edge = tab.summary_tree.master
        right = edge.winfo_rootx() + edge.winfo_width()
        bottom = tab.frame.winfo_rooty() + tab.frame.winfo_height()
        if int(tab.summary_tree.cget("height")) > BANNER_ROWS or \
                not tab.summary_scroll.winfo_ismapped():
            out.append(f"with every banner family listed the Banners list "
                       f"shows {tab.summary_tree.cget('height')} rows, "
                       f"scrollbar mapped: "
                       f"{bool(tab.summary_scroll.winfo_ismapped())}. It "
                       f"shows {BANNER_ROWS} and scrolls past them, or the "
                       f"standings under it run off the window.")
        rift = tab.rift_list.frame
        if rift.winfo_rootx() + rift.winfo_width() != right:
            out.append(f"past its room the {RIFT_TITLE} list ends at "
                       f"{rift.winfo_rootx() + rift.winfo_width()}, the "
                       f"Banners list at {right}: it grows up to that "
                       f"list's width and stops there.")
        # Past the banners' room, the pair takes the window's whole
        # width, under the pulls list, which ends above it.
        offensive, sortie = tab.offensive_list.frame, tab.sortie_list.frame
        pulls_right = pulls.winfo_rootx() + pulls.winfo_width()
        if not tab._wide or sortie.winfo_rootx() + sortie.winfo_width()                 != pulls_right:
            out.append(f"with both lists past the banners' room, the "
                       f"{OFFENSIVE_TITLE} and {SORTIE_TITLE} lists end at "
                       f"{sortie.winfo_rootx() + sortie.winfo_width()}, the "
                       f"pulls list at {pulls_right}: between them they take "
                       f"the window's whole width.")
        if pulls.winfo_rooty() + pulls.winfo_height() > offensive.winfo_rooty():
            out.append(f"the pulls list ends at "
                       f"{pulls.winfo_rooty() + pulls.winfo_height()}, past "
                       f"the {OFFENSIVE_TITLE} list's top at "
                       f"{offensive.winfo_rooty()}: across the window, the "
                       f"pair takes the room under it.")
        # At the window's foot, the Offensive's the taller, their tops
        # level.
        if tab.pair.winfo_rooty() + tab.pair.winfo_height() != foot                 or sortie.winfo_rooty() != offensive.winfo_rooty():
            out.append(f"the {OFFENSIVE_TITLE} list's top is at "
                       f"{offensive.winfo_rooty()}, the {SORTIE_TITLE} "
                       f"list's at {sortie.winfo_rooty()}, and the two end "
                       f"at {tab.pair.winfo_rooty() + tab.pair.winfo_height()}"
                       f" where the window's foot is {foot}: they sit at the "
                       f"foot, tops level.")
        # Each shows as many seasons as the other: their widths over each
        # list's average season, a season apart at most.
        counts = []
        for parts in (tab.offensive_list, tab.sortie_list):
            seasons = sum(1 for c in parts.data["columns"]
                          if not str(c).startswith("gap"))
            per = (tab._columns_width(parts.data)
                   + px(STANDINGS_COLUMN_GAP)) / seasons
            counts.append(int(parts.holder.cget("width")) / per)
        if abs(counts[0] - counts[1]) > 1:
            out.append(f"the {OFFENSIVE_TITLE} list shows "
                       f"{counts[0]:.1f} seasons and the {SORTIE_TITLE} list "
                       f"{counts[1]:.1f}: they share their room so that "
                       f"each shows as many as the other.")
        for title, parts, _table, _registered in lists:
            frame = parts.frame
            over = frame.winfo_rootx() + frame.winfo_width() - right
            if parts is tab.rift_list and over > 0:
                out.append(f"the {title} list runs {over}px past the Banners "
                           f"list's right edge in a default-sized window, "
                           f"widening their column into the pulls list.")
            short = max(frame.winfo_reqheight() - frame.winfo_height(),
                        frame.winfo_rooty() + frame.winfo_height() - bottom)
            if short > 0:
                out.append(f"the {title} list is cut {short}px short at the "
                           f"bottom of a default-sized window.")
            wide = tab._columns_width(parts.data) > int(
                parts.holder.cget("width"))
            if not wide:
                out.append(f"the {title} list holds {STANDINGS_SEASONS} "
                           f"seasons without "
                           f"scrolling; the test no longer reaches its edge.")
            if wide != bool(parts.scroll.winfo_ismapped()):
                out.append(f"the {title} list's scrollbar is "
                           f"{'hidden' if wide else 'shown'} with its "
                           f"seasons {'past' if wide else 'inside'} its "
                           f"room.")
            if parts.data.xview()[0] != 0:
                out.append(f"the {title} list opens scrolled to "
                           f"{parts.data.xview()}; the newest season, at "
                           f"its left, belongs in view.")
    finally:
        optimizer.raw_data, tab.stats = saved
        if history is not None:
            history.overall.fastest = fastest
        tab._show_banner_rows(families)
        tab._fill_overall()
        tab._fill_standings()
        if added:
            notebook.forget(tab.frame)
        if before:
            notebook.select(before)
        root.withdraw()
    return out


def _offensive_stars_carry_their_tip(tab):
    """The Full-Scale Offensive list's first Score row is underlined and
    tips the score each star asks for; no other row of it does. Hovered,
    it turns the pointer and arms the tip; left, it puts both back.

    A row is no widget, so the tip rides on `<Motion>` and the row is
    found by its name: a renamed row loses the tip without a word.

    Returns a list of complaints.
    """
    import stats_history as sh
    from views.gacha_history import ROW_TIPS, TIP_TAG
    from ui.utils.tooltip import HOVER_CURSOR

    out = []
    labels = tab.offensive_list.labels
    rows = {str(labels.item(iid)["values"][0]): iid
            for iid in labels.get_children()}
    tipped = sorted(name for name, iid in rows.items()
                    if TIP_TAG in (labels.item(iid, "tags") or ()))
    if tipped != sorted(set(ROW_TIPS) & set(rows)) or not tipped:
        out.append(f"the Full-Scale Offensive rows underlined for a tip "
                   f"are {tipped}, not the ones ROW_TIPS names, "
                   f"{sorted(ROW_TIPS)}, among {sorted(rows)}.")
        return out
    tip = ROW_TIPS[tipped[0]]
    for stars, score in sh.OFFENSIVE_STAR_SCORES:
        line = "%s %s Score" % (sh.STARS % stars, format(score, ","))
        if line not in tip.splitlines():
            out.append(f"the {tipped[0]} tip lacks {line!r}: {tip!r}.")
    if not tab._tip_font.actual("underline"):
        out.append("a tipped row's font is not underlined, so nothing says "
                   "the row has a tip.")
    # Hovered through `_row_tip` with the row put under the pointer: an
    # unmapped list answers no row for any y.
    labels.identify_row = lambda _y: rows[tipped[0]]
    try:
        tab._row_tip(labels, 0)
        hovered = (str(labels.cget("cursor")),
                   tab.tooltip._after_id is not None)
        tab._row_tip(labels, None)
        left = (str(labels.cget("cursor")), tab.tooltip._after_id is not None)
    finally:
        del labels.identify_row
        tab.tooltip.hide()
    if hovered != (HOVER_CURSOR, True) or left != ("", False):
        out.append(f"hovering {tipped[0]} gives cursor and armed tip "
                   f"{hovered}, and leaving it {left}: expected "
                   f"{(HOVER_CURSOR, True)} and then {('', False)}.")
    return out


def _rift_divisions_take_their_colours(tab):
    """Each Great Rift division's row is drawn in that division's
    colour, its name and its seasons alike, and no other row is.

    The rows are matched to divisions by name, so a division renamed on
    one side and not the other loses its colour without a word -- the
    two tables are held to name the same six.

    Returns a list of complaints.
    """
    import stats_history as sh
    from views.gacha_history import DIVISION_COLOURS, DIVISION_TAG

    out = []
    named = set(sh.RIFT_DIVISION_ROWS.values())
    if named != set(DIVISION_COLOURS):
        out.append(f"the Great Rift's division rows name {sorted(named)} and "
                   f"their colours {sorted(DIVISION_COLOURS)}; a division "
                   f"in one and not the other is drawn uncoloured.")
    optimizer = tab.optimizer
    saved = getattr(optimizer, "raw_data", None), tab.stats
    try:
        optimizer.raw_data, tab.stats = _standings(2), None
        tab._fill_standings()
        parts = tab.rift_list
        seen = set()
        for a, b in zip(parts.labels.get_children(),
                        parts.data.get_children(), strict=True):
            name = str(parts.labels.item(a)["values"][0])
            division = sh.RIFT_DIVISION_ROWS.get(name)
            want = (DIVISION_TAG % division,) if division else ()
            for tree, item, which in ((parts.labels, a, "name"),
                                      (parts.data, b, "seasons")):
                got = tuple(tree.item(item, "tags") or ())
                if got != want:
                    out.append(f"the Great Rift row {name!r}'s {which} "
                               f"carry tags {got}, not {want}.")
                elif division and str(tree.tag_configure(
                        want[0], "foreground")) != DIVISION_COLOURS.get(
                            division):
                    out.append(f"the Great Rift row {name!r}'s {which} are "
                               f"not drawn in its division's colour, "
                               f"{DIVISION_COLOURS.get(division)}.")
            if division:
                seen.add(division)
        if seen != named:
            out.append(f"the Great Rift list drew division rows for "
                       f"{sorted(seen)}, not all of {sorted(named)}.")
    finally:
        optimizer.raw_data, tab.stats = saved
        tab._fill_standings()
    return out


def _hidden_tab_catches_up(tab, title, refresh, draws):
    """Refresh `tab` while another tab shows, then show it: which of
    `draws` (method names) ran each time. Returns (while hidden, when
    shown) as {name: calls}."""
    from tkinter import ttk

    notebook = tab.context.notebook
    other = ttk.Frame(notebook)
    notebook.add(tab.frame, text=title)
    notebook.add(other, text="Other")
    counts = {name: [0, 0] for name in draws}
    phase = [0]
    real = {name: getattr(tab, name) for name in draws}

    def spy(name):
        def wrapped(*a, **k):
            counts[name][phase[0]] += 1
            return real[name](*a, **k)
        return wrapped

    for name in draws:
        setattr(tab, name, spy(name))
    try:
        notebook.select(other)
        refresh()
        phase[0] = 1
        notebook.select(tab.frame)
        # Handled at once rather than queued, so no other pending
        # timer of the tabs runs with it.
        notebook.event_generate("<<NotebookTabChanged>>")
    finally:
        for name in draws:
            setattr(tab, name, real[name])
        notebook.forget(other)
        notebook.forget(tab.frame)
    return ({n: c[0] for n, c in counts.items()},
            {n: c[1] for n, c in counts.items()})


def _checklist_module_rows_take_the_middle(tab):
    """A module row draws label, window, count, each through a tab.

    The window sits in a column of its own, right-aligned between the
    label and the values (`MIDDLE_ROWS`), and the count at the value
    stop. Written with spaces, the count would land wherever the
    window's words end.

    Returns a list of complaints.
    """
    import tkinter as tk
    from views import checklist as mod
    held = tab.column_texts.get("Weekly")
    if held is None:
        return ["the Weekly column built no Text to read."]
    text, _rows = held
    lines = text.get("1.0", tk.END).split(mod.LINE_SEP)
    found = [(n, line) for n, line in enumerate(lines, 1)
             if line.startswith("Delegation Module")]
    if len(found) != 2:
        return [f"the Weekly column draws {len(found)} Delegation Module "
                f"rows, not 2."]
    out = []
    for number, line in found:
        parts = line.split(mod.COLUMN_SEP)
        tags = text.tag_names("%d.0" % number)
        if len(parts) != 3 or mod.MIDDLE_STOP_TAG not in tags:
            out.append(
                f"a Delegation Module row draws {line!r} with tags "
                f"{tags!r}: its window and its count each reach their "
                f"column through a tab, at the middle column's stops.")
    return out


def _checklist_prices_apart_take_the_middle(tab):
    """A shop row priced apart draws checkbox, price, count, each through
    a tab, the price in the shop heading's colour.

    The Prism Module shop's Lumina Lens costs Prism Lens, not the shop's
    Prism Film: its price sits in a middle column of the shop's own
    (`SHOP_PRICE_APART`), the count at the value stop. Written with
    spaces, the count would land wherever the price's words end; drawn
    in the row's red or green, the price would read as a verdict.

    Returns a list of complaints.
    """
    from views import checklist as mod
    out, seen = [], 0
    for title, (text, rows) in tab.column_texts.items():
        lines = mod._value_lines(tuple(((key, label),) for key, label, _w
                                       in rows))
        heads = mod._value_blocks(rows)
        for at, (key, _label, _widest) in enumerate(rows):
            words = mod.SHOP_PRICE_APART.get(key)
            if not words:
                continue
            seen += 1
            line = lines[at]
            drawn = text.get("%d.0" % line, "%d.end" % line)
            parts = drawn.split(mod.COLUMN_SEP)
            tags = text.tag_names("%d.0" % line)
            price = text.search(words, "%d.0" % line, "%d.end" % line)
            colour = mod._label_tag(heads[key], {
                k: label for k, label, _w in rows}[heads[key]])
            if (len(parts) != 3 or parts[1] != words
                    or mod.MIDDLE_STOP_PREFIX + heads[key] not in tags):
                out.append(
                    f"the {title!r} row {key!r} draws {drawn!r} with tags "
                    f"{tags!r}: its price and its count each reach their "
                    f"column through a tab, at its shop's middle stops.")
            elif not price or not set(colour) <= set(text.tag_names(price)):
                out.append(
                    f"the {title!r} row {key!r} draws its price in "
                    f"{text.tag_names(price) if price else ()!r}, not its "
                    f"shop heading's {colour!r}.")
    if not seen:
        # A shop may sell nothing apart from its own currency, so none
        # drawn is no fault -- only coverage this run did not have.
        note("no shop row priced apart from its shop was drawn, so the "
             "middle column's drawing was not checked")
    return out


def _checklist_reserve_follows_readings(tab):
    """An event reading a digit wider moves the Events' deadlines.

    Each event row reserves room for its own reading's shape
    (`size_event_readings`), so the deadlines' stop follows the widest
    live reading -- and a column whose rows draw the same but reserve
    differently has to be rebuilt, since a patch keeps the old stops
    and the wider reading runs into the deadline. A claim that adds no
    digit must change nothing.

    Returns a list of complaints.
    """
    import time as _time
    from views import checklist as mod
    now = _time.time()
    name = "event_schedule_probe_reserve_1"
    key = mod.EVENT_KEY_PREFIX + name
    raw = {"event_schedules": {"EVENT_SCHEDULE": {name: {
        "start_time": int(now - 3600), "end_time": int(now + 3 * 86400)}}}}
    tag = mod.COUNTDOWN_STOP_PREFIX + mod.COUNTDOWN_EVENTS

    def deadline_stop(words):
        readings = mod._readings(raw, now)
        readings[key] = ((words, mod.TODO),
                         ("3d left", mod.LATER))
        tab._rebuild_columns(raw, readings)
        for (text, rows) in tab.column_texts.values():
            if any(row[0] == key for row in rows):
                stops = text.tk.splitlist(text.tag_cget(tag, "tabs"))
                return int(float(str(stops[1]))) if len(stops) > 1 else None
        return None

    try:
        narrow, same, wide = (deadline_stop(words)
                              for words in ("3/9", "4/9", "13/19"))
    finally:
        tab.refresh_checklist()
    if None in (narrow, same, wide):
        return [f"the probe event drew no Events stops ({narrow}, {same}, "
                f"{wide}), so nothing about its reserve was measured."]
    out = []
    if wide <= narrow:
        out.append(
            f"an event reading `13/19` where it read `3/9` left the "
            f"deadlines' stop at {wide}px from {narrow}: the column was "
            f"patched with the old stops, and the wider reading runs into "
            f"its deadline.")
    if same != narrow:
        out.append(
            f"a claim adding no digit (`3/9` to `4/9`) moved the deadlines' "
            f"stop from {narrow}px to {same}: digits share one width, so "
            f"nothing should move.")
    return out


def _checklist_records_while_hidden(tab):
    """A hidden Checklist records from the snapshot and draws later.

    The refresh RECORDS as it reads -- finished streaks, the floor
    clock, the currency ledger -- and the game purges what those are
    read from, so a record skipped on one snapshot can be gone by the
    next. Only the drawing may wait for the tab to be shown, and it
    must happen when it is.

    Returns a list of complaints.
    """
    records = ("_recall_streaks", "_settle_floors", "_rates")
    hidden, shown = _hidden_tab_catches_up(
        tab, "Checklist", tab.refresh_checklist,
        records + ("_rebuild_columns",))
    out = []
    skipped = [n for n in records if not hidden[n]]
    if skipped:
        out.append(
            f"a Checklist refresh while another tab showed skipped "
            f"{', '.join(skipped)}. Those record from the snapshot, and "
            f"what they read is purged by the game; only the drawing may "
            f"wait for the tab to be shown.")
    if hidden["_rebuild_columns"]:
        out.append(
            "a Checklist refresh while another tab showed built its "
            "columns anyway. That is most of a refresh, and it sits in "
            "every capture reload for a tab nobody is looking at.")
    if shown["_rebuild_columns"] != 1:
        out.append(
            f"showing the Checklist after a hidden refresh built its "
            f"columns {shown['_rebuild_columns']} times, not once. It "
            f"would show the rows of whenever it was last visible.")
    return out


def _units_rows_read(tab):
    """The two rows under Main Stats say what `fragment_costs` works out:
    the figure in a column of its own, right-aligned, so the two last
    digits line up; green and spare, or red with a minus and the runs;
    blank with nothing loaded; and every list refresh reads them.

    Drawn from a hand-made holding, so this holds whatever the snapshot
    holds. Returns a list of complaints.
    """
    from types import SimpleNamespace
    import fragment_costs as fc
    import game_client
    from game_data import RARITY_COLORS
    from views import inventory as inv_view
    out = []
    real, hidden = tab.context.optimizer, tab.is_hidden
    calls = []
    tab.is_hidden = lambda: False
    was = tab._refresh_units
    tab._refresh_units = lambda: calls.append(1)
    try:
        tab.refresh_inventory()
    finally:
        tab._refresh_units = was
    if not calls:
        out.append("a list refresh does not read the Units rows: they keep "
                   "the first load's figures all session")
    cost = sum(step[0] for step in
               game_client.known_fragment_costs()[4][:fc.LEVEL_FLOOR])

    def show(units):
        tab.context.optimizer = SimpleNamespace(
            fragments=[SimpleNamespace(rarity_num=4, level=0)],
            raw_data={"characters": {"currencies": {
                str(fc.UNITS): {"amount": units}}}})
        tab._refresh_units()

    try:
        show(cost + 500)
        if tab.units_needed_label.cget("text") != f"{cost:,}":
            out.append(f"the upper row reads "
                       f"{tab.units_needed_label.cget('text')!r}, not "
                       f"{cost:,}")
        if tab.units_needed_words.cget("text") != inv_view.UNITS_NEEDED_WORDS \
                or tab.units_core_words.cget("text") != inv_view.UNITS_CORE_WORDS:
            out.append("the upper row's words are missing")
        if str(tab.units_core_words.cget("foreground")) != RARITY_COLORS[3]:
            out.append("Core of Memory is not in the Rare rarity's blue")
        if (tab.units_spare_label.cget("text"),
                str(tab.units_spare_label.cget("foreground")),
                tab.units_spare_words.cget("text")) != (
                "500", tab.colors["green"], inv_view.UNITS_SPARE_WORDS):
            out.append("Units over the sum do not read green and spare")
        show(0)
        if (tab.units_spare_label.cget("text"),
                str(tab.units_spare_label.cget("foreground"))) != (
                f"-{cost:,}", tab.colors["red"]):
            out.append(f"a shortfall reads "
                       f"{tab.units_spare_label.cget('text')!r} in "
                       f"{tab.units_spare_label.cget('foreground')}, not red "
                       f"with a minus")
        if tab.units_spare_words.cget("text") != inv_view.UNITS_RUNS_WORDS % "1":
            out.append(f"a shortfall's words read "
                       f"{tab.units_spare_words.cget('text')!r}")
        for label in (tab.units_needed_label, tab.units_spare_label):
            if "e" not in str(label.grid_info().get("sticky")) \
                    or int(label.grid_info().get("column", -1)) != 0:
                out.append("a figure is not right-aligned in the column "
                           "they share: the last digits part")
        tab.context.optimizer = SimpleNamespace(fragments=[], raw_data={})
        tab._refresh_units()
        if tab.units_needed_label.cget("text") \
                or tab.units_spare_words.cget("text"):
            out.append("the rows read figures with nothing loaded")
    finally:
        tab.context.optimizer = real
        tab._refresh_units()
        try:
            del tab.is_hidden
        except AttributeError:
            tab.is_hidden = hidden
    return out


def _inventory_catches_up_when_shown(tab):
    """The Memory Fragments list skips a hidden refresh and makes it up.

    Scoring every fragment under every preset and rewriting the list is
    the costliest part of a snapshot load, and a capture reloads after
    every save. So it must NOT run while another tab shows, and MUST
    run, once, when this tab is shown -- or the list shows the scores
    of whenever it was last visible.

    Returns a list of complaints.
    """
    hidden, shown = _hidden_tab_catches_up(
        tab, "Memory Fragments", tab.refresh_inventory,
        ("_display_inventory_sorted",))
    out = []
    if hidden["_display_inventory_sorted"]:
        out.append("the Memory Fragments list redrew while another tab "
                   "was showing. That redraw sits in every capture "
                   "reload.")
    if shown["_display_inventory_sorted"] != 1:
        out.append(
            f"the Memory Fragments list redrew "
            f"{shown['_display_inventory_sorted']} times when shown after "
            f"a skipped refresh, not once.")
    return out


def _stand_in_fragment(fid, level, substats):
    """A Legendary fragment with a Flat ATK main."""
    from models.memory_fragment import MemoryFragment
    stats = [{"slot": 0, "type": 0, "stat": "S_ATK_INC_ADD_OUT", "value": 60}]
    for n, (raw, value) in enumerate(substats, 1):
        stats.append({"slot": n, "type": 1, "stat": raw, "value": value})
    return MemoryFragment.from_json({"id": fid, "res_id": 1014101,
                                     "level": level, "stat_list": stats})


def _band_scene():
    """Stand-ins for the Memory Fragments tab's Potential columns, so
    every number they show is known: two presets, the weights Gear
    Score applied, and three fragments -- a +0 with three substats, a
    +3 with four, and a +5 with nothing left to roll."""
    from game_data import STATS
    from models.memory_fragment import (compute_fragment_potential,
                                        compute_gs_bounds)

    rolled = {info[0]: 0.0 for info in STATS.values() if info[3] > 0}
    scene = SimpleNamespace(
        presets=[("Spiky", {**rolled, "Extra DMG%": 1.0, "HP%": 1.0}),
                 ("Steady", {**rolled, "Flat DEF": 1.0, "DEF%": 1.0,
                             "CRate": 1.0})],
        applied={**rolled, "CRate": 1.0, "CDmg": 1.0, "ATK%": 0.5},
        main="Flat ATK")
    scene.frags = [
        _stand_in_fragment(9001, 0, [
            ("S_CRI_INC_ADD", 1.6), ("S_DEF_INC_ADD_OUT", 4),
            ("S_HP_INC_RATE_OUT", 1.1)]),
        _stand_in_fragment(9002, 3, [
            ("S_DOT_ATK_DMG_RATE_INC_ADD", 2.8), ("S_DEF_INC_ADD_OUT", 5),
            ("S_ATK_INC_RATE_OUT", 1.0), ("S_CRI_DMG_RATE_INC_ADD", 3.2)]),
        _stand_in_fragment(9003, 5, [
            ("S_CRI_INC_ADD", 1.6), ("S_DEF_INC_ADD_OUT", 4),
            ("S_HP_INC_RATE_OUT", 1.1), ("S_ATK_INC_RATE_OUT", 1.2)]),
    ]
    scene.applied_bounds = compute_gs_bounds(scene.applied,
                                             exclude_stat=scene.main)
    for f in scene.frags:
        f.potential_low, f.potential_high = compute_fragment_potential(
            f, scene.applied, scene.applied_bounds)
    return scene


def _scene_expected(scene, likely):
    """{id: (Potential, Highest Potential, Highest GS preset)} as the tab
    should show them for `scene`, every band worked out plainly."""
    from models.memory_fragment import (
        compute_fragment_gs, compute_fragment_potential,
        compute_fragment_potential_band, compute_gs_bounds)
    out = {}
    for f in scene.frags:
        shown = (compute_fragment_potential_band(f, scene.applied,
                                                 scene.applied_bounds)
                 if likely else (f.potential_low, f.potential_high))
        best = None
        best_gs = None
        for index, (name, weights) in enumerate(scene.presets):
            bounds = compute_gs_bounds(weights, exclude_stat=scene.main)
            gs = compute_fragment_gs(f, weights, bounds)
            if best_gs is None or gs > best_gs[0]:
                best_gs = (gs, name)
            low, high = compute_fragment_potential(f, weights, bounds)
            if likely:
                band = compute_fragment_potential_band(f, weights, bounds)
                rank, pair = (band[1], high, -index), band
            else:
                rank, pair = (high, -index), (low, high)
            if best is None or rank > best[0]:
                best = (rank, (pair[0], pair[1], name))
        out[f.id] = (shown, best[1], best_gs[1])
    return out


def _scene_cells(potential, highest, gs_name):
    """The Potential and Highest Potential cells for worked-out values."""
    low, high = potential
    pot = f"{low:.0f}-{high:.0f}" if low != high else "-"
    low, high, name = highest
    if low == high:
        hpot = f"- [{gs_name}]"
    else:
        hpot = f"{low:.0f}-{high:.0f} [{name}]"
        if gs_name != name:
            hpot += f", GS [{gs_name}]"
    return pot, hpot


def _scored(f):
    """What `_score_rows` left on a fragment for its Potential columns."""
    return (getattr(f, "band_pending", False), f.shown_potential,
            (f.highest_preset_potential_low, f.highest_preset_potential_high,
             f.highest_preset_potential_name),
            f.highest_preset_gs_name)


@contextlib.contextmanager
def _staged(tab, scene):
    """`tab` scoring against `scene`'s presets and applied weights, with
    no Upgrade Log filter. Yields a setter for the Upgrade Log Settings
    box and the middle 80%, and puts everything back after."""
    ctx = tab.context
    sm = ctx.settings_manager
    key = "upgrade_log_likely_potential"
    before = (tab.inv_use_log_filters_var.get(), sm.get(key, False),
              ctx.scoring_tab, tab.inv_filtered_data, tab._no_presets,
              tab.inv_sort_col, tab.inv_sort_reverse)
    tab._presets_for_highest_gs = lambda: list(scene.presets)
    tab._log_filtered_preset_names = lambda: None
    ctx.scoring_tab = SimpleNamespace(
        applied_weights=lambda: dict(scene.applied))

    def stage(box, likely):
        tab.inv_use_log_filters_var.set(box)
        sm.set(key, likely)

    try:
        yield stage
    finally:
        del tab._presets_for_highest_gs
        del tab._log_filtered_preset_names
        tab.inv_use_log_filters_var.set(before[0])
        sm.set(key, before[1])
        ctx.scoring_tab = before[2]
        tab.inv_filtered_data = before[3]
        tab._no_presets = before[4]
        tab.inv_sort_col, tab.inv_sort_reverse = before[5], before[6]
        tab._display_inventory_sorted()


def _potential_columns_take_the_middle_80(tab):
    """The Memory Fragments tab shows the middle 80% exactly when asked.

    It follows the Upgrade Log's `Show Potential's middle 80%` while its
    own Upgrade Log Settings box is on, and only then. Wrong either way
    reads as ordinary numbers: a full range where a band was asked for,
    or the reverse. The Potential column takes the weights Gear Score
    last applied, and the Highest Potential column the band of the
    preset it names -- never another preset's, nor the named one's full
    range. The search that picks the preset is `check_potential_band`'s.

    Returns a list of complaints.
    """
    scene = _band_scene()
    out = []
    if _scene_expected(scene, True) == _scene_expected(scene, False):
        out.append("the stand-in fragments show the same numbers with the "
                   "middle 80% on and off, so this proves nothing: give "
                   "one of them levels left to roll.")
    with _staged(tab, scene) as stage:
        for box, likely in ((True, True), (True, False), (False, True)):
            stage(box, likely)
            tab._score_rows(scene.frags)
            tab.inv_filtered_data = list(scene.frags)
            tab._display_inventory_sorted()
            want = _scene_expected(scene, box and likely)
            state = (f"with the Upgrade Log Settings box "
                     f"{'on' if box else 'off'} and the middle 80% "
                     f"{'on' if likely else 'off'}")
            for f in scene.frags:
                got = _scored(f)[1:]
                if got != want[f.id]:
                    out.append(
                        f"{state}, a fragment's Potential and Highest "
                        f"Potential work out as {got}, not "
                        f"{want[f.id]}. See `_score_rows` and "
                        f"`_likely_potential` in ui/tabs/inventory_tab.py.")
                    continue
                shown = (tab.inv_tree.set(str(f.id), "potential"),
                         tab.inv_tree.set(str(f.id), "highest_potential"))
                if shown != _scene_cells(*want[f.id]):
                    out.append(
                        f"{state}, a fragment's row shows {shown}, where "
                        f"what was worked out reads "
                        f"{_scene_cells(*want[f.id])}. See "
                        f"`_display_inventory_sorted`.")
    return out


def _bands_left_over_are_finished_later(tab):
    """Bands a refresh has no time for are worked out between events.

    `_score_rows` works bands out for `BAND_BUDGET_S` and leaves the
    rest to `_finish_bands`, a slice at a time, so a cold refresh never
    holds the UI thread for the second or more they take. Four ways to
    be wrong, none of them loud: a fragment left pending for good;
    slices that finish without a redraw, leaving `PENDING_CELL` on
    screen; slices finishing while another tab shows without leaving
    this one to catch up when shown; and a slice of a superseded
    refresh writing over the newer one's. With no time at all for
    bands, every band still to roll is left over; the slices run by
    hand, as no event loop runs here.

    Returns a list of complaints.
    """
    import models.memory_fragment as mf
    import ui.tabs.inventory_tab as inv
    import views.inventory as inv_view

    scene = _band_scene()
    want = _scene_expected(scene, True)
    rolling = {f.id for f in scene.frags if f.level < 5}
    scheduled = []
    budget = inv.BAND_BUDGET_S
    out = []

    def run_every_slice():
        runs = 0
        while scheduled and runs < 10000:
            func, args = scheduled.pop(0)
            func(*args)
            runs += 1

    with _staged(tab, scene) as stage:
        stage(True, True)
        inv.BAND_BUDGET_S = 0
        tab.frame.after = lambda _ms, func, *args: scheduled.append(
            (func, args))
        # Which tab the checks' notebook shows is whatever an earlier
        # check left, so both answers are set here.
        tab.is_hidden = lambda: True
        try:
            mf._BAND_CACHE.clear()
            tab._stale = False
            tab._score_rows(scene.frags)
            run_every_slice()
            if not tab._stale:
                out.append(
                    "slices finishing while another tab shows leave the "
                    "Memory Fragments tab showing `PENDING_CELL` when it "
                    "is next opened: `_finish_bands` must mark it stale.")
            tab.is_hidden = lambda: False
            mf._BAND_CACHE.clear()
            tab._score_rows(scene.frags)
            tab.inv_filtered_data = list(scene.frags)
            tab._display_inventory_sorted()
            for f in scene.frags:
                waiting = tab.inv_tree.set(str(f.id), "potential") \
                    == inv_view.PENDING_CELL
                if waiting != (f.id in rolling):
                    out.append(
                        f"with no time for bands, a fragment "
                        f"{'with' if f.id in rolling else 'without'} "
                        f"levels left to roll shows "
                        f"{tab.inv_tree.set(str(f.id), 'potential')!r} "
                        f"for its Potential. See `_score_rows` and "
                        f"`cached_potential_band`.")
            if len(scheduled) != 1:
                out.append(f"a refresh leaving bands over arranged "
                           f"{len(scheduled)} slices to finish them, not "
                           f"one.")
            tab._score_rows(scene.frags)
            if scheduled:
                superseded, args = scheduled.pop(0)
                before = [_scored(f) for f in scene.frags]
                superseded(*args)
                if [_scored(f) for f in scene.frags] != before:
                    out.append(
                        "a slice of a superseded refresh still wrote its "
                        "bands. A newer refresh's weights can then be "
                        "overwritten by an older one's -- see "
                        "`_finish_bands`' generation test.")
            run_every_slice()
            for f in scene.frags:
                if _scored(f) != (False, *want[f.id]):
                    out.append(
                        f"once every slice has run, a fragment reads "
                        f"{_scored(f)}, not {(False, *want[f.id])}.")
                    continue
                shown = (tab.inv_tree.set(str(f.id), "potential"),
                         tab.inv_tree.set(str(f.id), "highest_potential"))
                if shown != _scene_cells(*want[f.id]):
                    out.append(
                        f"once every slice has run, a fragment's row "
                        f"still shows {shown}, not "
                        f"{_scene_cells(*want[f.id])}: the slices "
                        f"finished without a redraw.")
        finally:
            inv.BAND_BUDGET_S = budget
            del tab.frame.after
            del tab.is_hidden
            tab._stale = False
    return out


def _level_filter_keeps_one_level(tab):
    """The Level filter offers every level and `All`, and a level
    chosen keeps exactly the fragments at it -- no fewer, since the
    filter is the only way to see them all at once.

    Read against the loaded snapshot; with none, only the choices are.

    Returns a list of complaints.
    """
    from game_data.constants import MAX_LEVEL
    from views import inventory as inv_view
    out = []
    want = [inv_view.LEVEL_ALL] + [str(n) for n in range(MAX_LEVEL + 1)]
    if list(tab.inv_level_combo.cget("values")) != want:
        out.append(f"the Level filter offers "
                   f"{list(tab.inv_level_combo.cget('values'))}, not {want}.")
    if tab.inv_level_var.get() != inv_view.LEVEL_ALL:
        out.append(f"the Level filter starts on "
                   f"{tab.inv_level_var.get()!r}, not {inv_view.LEVEL_ALL!r}: "
                   f"the tab would open on a subset with nothing saying so.")
    frags = list(getattr(tab.optimizer, "fragments", ()) or ())
    if not frags:
        return out
    tab.is_hidden = lambda: False
    try:
        tab.refresh_inventory()
        every = list(tab.inv_filtered_data)
        levels = {f.level for f in every}
        # The lowest and the highest held: a filter keeping a level and
        # those above it, or below it, passes at one end and not the
        # other.
        for level in sorted({min(levels), max(levels)}):
            tab.inv_level_var.set(str(level))
            tab.refresh_inventory()
            got = tab.inv_filtered_data
            expected = [f for f in every if f.level == level]
            if any(f.level != level for f in got) \
                    or len(got) != len(expected):
                out.append(f"Level {level} keeps {len(got)} fragment(s), "
                           f"{sum(f.level != level for f in got)} of them "
                           f"at another level, where {len(expected)} of "
                           f"the unfiltered list are at it.")
    finally:
        tab.inv_level_var.set(inv_view.LEVEL_ALL)
        del tab.is_hidden
        tab.refresh_inventory()
    return out


def _assigned_only_steps_aside_for_log_settings(tab):
    """Assigned Presets Only is greyed out while Upgrade Log Settings is
    on, keeps its tick, and narrows again once that box is off.

    The Upgrade Log's Log Presets are assigned ones already, so the box
    changes nothing while the other is on, and a live box that changes
    nothing reads as broken. Wrong the other way, its tick is lost when
    the other box goes off, or it goes on narrowing while greyed out.
    Stand-in presets, one of two assigned, keep every answer known.

    Returns a list of complaints.
    """
    ctx = tab.context
    before = (tab.inv_use_log_filters_var.get(),
              tab.inv_only_assigned_presets_var.get(),
              ctx.preset_manager, ctx.character_preset_manager)
    ctx.preset_manager = SimpleNamespace(
        get_preset_names=lambda: ["Assigned", "Spare"],
        get_preset=lambda name: {})
    ctx.character_preset_manager = SimpleNamespace(
        assignments={"someone": "Assigned"})
    tab.refresh_inventory = lambda: None
    out = []

    def names():
        return [name for name, _weights in tab._presets_for_highest_gs()]

    try:
        tab.inv_only_assigned_presets_var.set(True)
        for box, state, want in ((True, "disabled", ["Assigned", "Spare"]),
                                 (False, "normal", ["Assigned"])):
            tab.inv_use_log_filters_var.set(box)
            tab._on_use_log_filters_toggle()
            said = f"with Upgrade Log Settings {'on' if box else 'off'}"
            got = str(tab.inv_only_assigned_check.cget("state"))
            if got != state:
                out.append(f"{said}, Assigned Presets Only is {got}, not "
                           f"{state}. See `_sync_assigned_only`.")
            if not tab.inv_only_assigned_presets_var.get():
                out.append(f"{said}, Assigned Presets Only lost its tick.")
            if names() != want:
                out.append(f"{said} and Assigned Presets Only ticked, the "
                           f"Highest columns choose among {names()}, not "
                           f"{want}. See `_presets_for_highest_gs`.")
    finally:
        del tab.refresh_inventory
        tab.inv_use_log_filters_var.set(before[0])
        tab.inv_only_assigned_presets_var.set(before[1])
        ctx.preset_manager, ctx.character_preset_manager = before[2:]
        tab._sync_assigned_only()
    return out


def _every_column_sorts_by_itself(tab):
    """Every column of the Memory Fragments list sorts by its own key.

    A column missing from `SORT_KEYS` sorts by GS when its heading is
    clicked, which reads as a sort that half works. A Sub column groups
    its rows by stat as the cells name it, the highest roll first, and
    a fragment without that substat last.

    Returns a list of complaints.
    """
    from views import inventory as inv

    out = []
    missing = [c for c in tab.inv_tree["columns"] if c not in inv.SORT_KEYS]
    if missing:
        out.append(f"the Memory Fragments columns {missing} have no sort "
                   f"key, so clicking one's heading sorts by GS. Add them "
                   f"to `SORT_KEYS` in ui/tabs/inventory_tab.py.")
    frags = [
        _stand_in_fragment(9011, 5, [("S_CRI_INC_ADD", 1.6)]),
        _stand_in_fragment(9012, 5, [("S_CRI_INC_ADD", 2.0)]),
        _stand_in_fragment(9013, 5, [("S_ATK_INC_RATE_OUT", 1.0)]),
        _stand_in_fragment(9014, 5, []),
    ]
    with _staged(tab, _band_scene()) as stage:
        stage(False, False)
        tab._score_rows(frags)
        tab.inv_filtered_data = frags
        tab.inv_sort_col = None
        tab.sort_inventory("sub1")
        order = list(tab.inv_tree.get_children())
    want = ["9013", "9012", "9011", "9014"]
    if order != want:
        out.append(f"sorting by Sub1 lists the rows {order}, not {want}: "
                   f"ATK% before Crit%, the higher Crit% first, and the "
                   f"fragment without a substat last.")
    return out


def _materials_catches_up_when_shown(tab):
    """The Materials tab skips a redraw while hidden and makes it up.

    A capture reloads the snapshot after every save, and every Capture
    Log line waits behind that reload -- so the Materials redraw, the
    costliest part of it after the fragment list, is skipped while
    another tab is showing. What that risks is quiet: a tab that never
    catches up shows the counts of whenever it was last visible. So the
    redraw must NOT happen while hidden, and MUST happen when the tab
    is selected.

    Returns a list of complaints.
    """
    from tkinter import ttk

    if not tab.optimizer.raw_data:
        return []                       # nothing loaded to redraw from
    notebook = tab.context.notebook
    other = ttk.Frame(notebook)
    notebook.add(tab.frame, text="Materials")
    notebook.add(other, text="Other")
    drawn = []
    real = tab._render_icons
    tab._render_icons = lambda quantities: drawn.append(quantities)
    try:
        notebook.select(other)
        tab.refresh_materials()
        while_hidden = len(drawn)
        notebook.select(tab.frame)
        # Handled at once rather than queued, so no other pending
        # timer of the tabs runs with it.
        notebook.event_generate("<<NotebookTabChanged>>")
        when_shown = len(drawn) - while_hidden
    finally:
        tab._render_icons = real
        notebook.forget(other)
        notebook.forget(tab.frame)
    out = []
    if while_hidden:
        out.append("the Materials tab redrew while another tab was "
                   "showing. That redraw sits in every capture reload, "
                   "and every Capture Log line waits behind it.")
    if when_shown != 1:
        out.append(f"the Materials tab redrew {when_shown} times when "
                   f"selected after a skipped refresh, not once. It would "
                   f"show the counts of whenever it was last visible.")
    return out


def _materials_rows_each_register(tab):
    """Every Materials row must own a figures block, and its own.

    The blocks are keyed by (column, row name) and filled in a loop
    whose variable once SHADOWED the row's name parameter -- so every
    row registered under the last figure's label instead, the keys
    collided, and nineteen rows became five. Nothing raised: the tab
    built, the icons drew, and only the rows that happened to win a key
    ever updated their numbers.

    Also holds each checkbox to its OWN column. One variable shared
    across the three would move all of them together, which reads as
    working until you own different amounts of the three generics.

    Returns a list of complaints.
    """
    from ui.tabs.materials_tab import COLUMN_SEP
    from views.materials import COLUMNS, TOTAL_LABEL

    out = []
    want = sum(len(spec.names) + (1 if spec.levelling else 0)
               for spec in COLUMNS)
    if len(tab.material_stats) != want:
        out.append(
            f"the Materials tab registered {len(tab.material_stats)} figure "
            f"blocks for {want} rows. Keys are (column, row name) and a "
            f"collision loses a row silently -- it still draws, it just "
            f"stops updating."
        )

    for spec_index, spec in enumerate(COLUMNS):
        for name in spec.names:
            key = (spec_index, name)
            if key not in tab.material_stats:
                out.append(f"no figures registered for {key}")
                continue
            # A block is ONE Text, so its figures are read off its lines
            # rather than off a dict of widgets. Every column in it is a
            # right-aligned tab stop, the label's included, so the line
            # OPENS with a tab and the label is the field after it.
            figures = tab.material_stats[key][0]
            drawn = [line.split(COLUMN_SEP)[1] for line
                     in figures.get("2.0", "end-1c").splitlines()]
            wanted = [TOTAL_LABEL] + [word for word, _cost in spec.targets]
            if drawn != wanted:
                out.append(
                    f"{key} carries figures {drawn}, not {wanted}"
                )
            if not tab.material_stats[key][6]:
                out.append(
                    f"{key} is a promotion row that refuses the column's "
                    f"generic. Its stand-in IS that family's bottom tier, "
                    f"so the checkbox has nothing left to do."
                )
        if spec.levelling and tab.material_stats.get(
                (spec_index, spec.levelling[0]), (None,) * 7)[6]:
            out.append(
                f"the {spec.key} column's EXP row takes the generic into "
                f"its total. A Certificate raises a level ceiling and buys "
                f"no exp, so the checkbox would inflate a figure that has "
                f"nothing to do with it -- and it would still look like a "
                f"number."
            )

    # What makes a column's icons line up is that every row is pinned
    # by its RIGHT edge, since every row ends in its icons. Centred
    # instead, a row reserving a different width is centred on less or
    # more and its icons land off the tier column above -- the generic
    # row had no figures block at all and sat 52px out that way, and
    # three rows now differ in width on purpose.
    holders = tab.get_frame().winfo_children()
    from ui.tabs.materials_tab import ICON_GAP_HALF, icon_size
    cell = icon_size()[0] + 2 * ICON_GAP_HALF
    for column in (holders[0].winfo_children() if holders else ()):
        parts = column.winfo_children()
        if len(parts) < 2:
            continue
        title = str(parts[0].cget("text"))
        for position, row in enumerate(parts[1].winfo_children()):
            halves = row.winfo_children()
            if not halves:
                continue
            if str(row.pack_info().get("anchor")) != "e":
                out.append(
                    f"{title!r} row {position} is anchored "
                    f"{row.pack_info().get('anchor')!r}, not 'e'. The rows "
                    f"are pinned by the right edge because that is where "
                    f"their icons are; anchored any other way, a row of a "
                    f"different width puts its icons off the column."
                )
            # And each row's icon half has to be a whole number of icon
            # cells wide, or the icons inside it sit off the tier
            # columns even with the row itself in the right place.
            span = halves[-1].winfo_reqwidth()
            if span % cell:
                out.append(
                    f"{title!r} row {position} has an icon block {span}px "
                    f"wide, which is not a multiple of an icon cell's "
                    f"{cell}px."
                )

    # The gaps ACROSS the block have to stay equal, and what keeps them
    # equal is where the tab's leftover width goes. Given to the content
    # cells it lands unequally -- the widest column keeps the least --
    # and the gaps ran 31, 19 and 5 that way. So: content columns take
    # no weight, and the odd columns between them share one uniform
    # group. Checked as configuration because the geometry that would
    # show it needs a mapped window.
    if holders:
        grid = holders[0]
        wanted = 2 * len(COLUMNS) + 1
        for index in range(wanted):
            weight = int(grid.grid_columnconfigure(index)["weight"])
            uniform = str(grid.grid_columnconfigure(index)["uniform"] or "")
            spacer = index % 2 == 1
            if spacer and (weight != 1 or not uniform):
                out.append(
                    f"Materials grid column {index} sits between two of the "
                    f"block's columns and is weight {weight}, uniform "
                    f"{uniform!r}. It has to take an equal share of the "
                    f"leftover width or the gaps across the block go uneven."
                )
            if not spacer and weight != 0:
                out.append(
                    f"Materials grid column {index} holds content and is "
                    f"weight {weight}. Leftover width given to a content "
                    f"cell is absorbed inside it, unequally."
                )

    variables = {id(var) for var in tab.include_generic_vars.values()}
    if len(variables) != len(COLUMNS):
        out.append(
            f"the {len(COLUMNS)} `Add to totals` checkboxes share "
            f"{len(variables)} variable(s). A column's generic stands in "
            f"for that column's bottom tier and no other's, so one switch "
            f"per column is the whole point of them."
        )
    return out


def _popup_sample_drives_its_own_width(root):
    """The audit's contributions sample must be wider than the button row.

    The popup's text field is packed to EXPAND, so whichever child asks
    for the most width sets the window and the field stretches to it.
    Where that child is the Close button, every horizontal reading
    inside the field describes the button's width instead of the
    field's own inset -- and reads as a plain miss at the site, which is
    the wrong place to look.

    A window manager's minimum width for a titled window is the other
    floor and cannot be queried; a sample wide enough to clear the
    button clears that too by a distance.

    Returns a list of complaints.
    """
    from tkinter import ttk
    from tkinter import font as tkfont
    from ui.spacing_registry import POPUP_SAMPLE
    from ui.utils.button_width import BUTTON_W_SMALL

    button = ttk.Button(root, text="Close", width=BUTTON_W_SMALL)
    try:
        root.update_idletasks()
        needs = button.winfo_reqwidth()
    finally:
        button.destroy()

    face = tkfont.Font(font=("Consolas", 10))
    lines = POPUP_SAMPLE.split("\n")
    # The field's own `padx` twice, and its pack pad twice.
    widest = max(face.measure(line) for line in lines) + 16
    out = []
    if widest <= needs:
        out.append(
            f"the audit's popup sample is {widest}px wide against a "
            f"{needs}px button row, so the text field stretches and every "
            f"horizontal gap measured inside it reads the stretch. Widen "
            f"POPUP_SAMPLE in ui/spacing_registry.py."
        )
    if not lines[0][:1].isupper():
        out.append(
            f"the popup sample's first line starts {lines[0][:1]!r}, not a "
            f"capital. Its top inset is read from the first CAPITAL."
        )
    if lines[-1][-1:] in tuple("gjpqy"):
        out.append(
            f"the popup sample's last line ends {lines[-1][-1]!r}, a "
            f"descender. Its bottom inset is read from the baseline, and a "
            f"descender reports three tighter than the rule asks."
        )
    return out


def _restore_dialog_frames_follow_the_rules(tab, root):
    """The Restore Defaults dialog's two panels, built without a window.

    Nothing else reaches inside this dialog: it exists only while the
    user has it open, so `setup_ui` never builds it and a name deleted
    from under it raises on a click rather than on a launch. The two
    frame builders take a plain parent, which is what lets them be
    exercised here -- building the real `Toplevel` would put a window on
    the maintainer's screen mid-check.

    What it holds them to is the pair of rules that share a lever
    everywhere else: a LabelFrame `padding` insets its All/None buttons
    and its content alike, so the left and right components stay 0 and
    the row comes from `make_all_none_row` rather than being built again
    by hand.

    Returns a list of complaints.
    """
    import tkinter as tk
    from tkinter import ttk

    parent = ttk.Frame(root)
    out = []
    try:
        missing_data, changed_data = {}, {}
        tab._build_missing_frame(
            parent, [("a", "Alpha"), ("b", "Beta")], missing_data)
        tab._build_changed_frame(
            parent, [("c", "Gamma")], changed_data, True)

        panels = [w for w in parent.winfo_children()
                  if w.winfo_class() == "TLabelframe"]
        if len(panels) != 2:
            return [f"the restore dialog built {len(panels)} panels, not 2"]

        for panel in panels:
            title = str(panel.cget("text"))
            padding = panel.cget("padding")
            parts = (padding if isinstance(padding, (tuple, list))
                     else str(padding).split())
            sides = [int(str(p)) for p in parts] or [0]
            left = sides[0]
            right = sides[2] if len(sides) > 3 else left
            if left or right:
                out.append(
                    f"the restore dialog's {title!r} panel carries "
                    f"padding {left} left / {right} right. That insets its "
                    f"All/None buttons and its rows alike, so `border edge "
                    f"-> button` and `border edge -> first non-button "
                    f"element` stop being separately settable."
                )
            labels = []
            for child in panel.winfo_children():
                for w in child.winfo_children():
                    if w.winfo_class() == "TButton":
                        labels.append(str(w.cget("text")))
            if sorted(labels) != ["All", "None"]:
                out.append(
                    f"the restore dialog's {title!r} panel holds buttons "
                    f"{sorted(labels)} rather than one All/None row. Every "
                    f"such row comes from `make_all_none_row`; a hand-built "
                    f"one is how the four tab panels drifted apart."
                )
    except Exception as e:                                # noqa: BLE001
        out.append(f"the restore dialog's frames raised while building: "
                   f"{type(e).__name__}: {e}")
    finally:
        try:
            parent.destroy()
        except tk.TclError:
            pass
    return out


# Which buttons each `messagebox` helper actually draws. A `default`
# naming anything else raises `invalid default button` from Tk -- at
# the moment the user clicks, never at import, never in a build.
MESSAGEBOX_BUTTONS = {
    "askyesno": {"yes", "no"},
    "askretrycancel": {"retry", "cancel"},
    "askokcancel": {"ok", "cancel"},
    "askyesnocancel": {"yes", "no", "cancel"},
    "showinfo": {"ok"},
    "showwarning": {"ok"},
    "showerror": {"ok"},
}

def _default_word(node):
    """The button a `default=` argument names, or None.

    Parsed rather than matched: the call spans lines and holds nested
    calls of its own, and a regex that walks parens is wrong the moment
    an argument carries two levels of them -- which the delete
    confirmation's `megabytes(book.stat().st_size)` does.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.lower()
    if isinstance(node, ast.Attribute):
        return node.attr.lower()
    return None


def _a_tooltip_marks_what_it_is_bound_to(root):
    """Anything carrying a tip says so before anyone hovers it.

    A tip nobody knows about is a tip nobody reads, and there is no way
    to see from the screen that a widget has one. Both marks are made
    inside `Tooltip.bind`, so that adding a tip is the only thing a
    caller has to remember -- this is what holds that: the underline,
    the cursor, and that neither costs the widget any size.

    Returns a list of complaints.
    """
    import tkinter as tk
    from tkinter import font as tkfont, ttk

    from ui.utils.tooltip import HOVER_CURSOR, Tooltip

    out = []
    tips = Tooltip({"bg": "#1e1e2e", "fg": "#cdd6f4", "accent": "#89b4fa",
                    "bg_light": "#313244"})
    label = ttk.Label(root, text="Archive: 1.3 MB")
    was = (label.winfo_reqwidth(), label.winfo_reqheight())
    tips.bind(label, "how much history it holds")
    face = tkfont.Font(font=label.cget("font"))
    if not int(face.cget("underline")):
        out.append(
            "a tip was bound to a label and its words were not underlined. "
            "Nothing else on screen says a widget has one.")
    if str(label.cget("cursor")) != HOVER_CURSOR:
        out.append(
            f"a tip was bound and the cursor stayed {label.cget('cursor')!r}, "
            f"not {HOVER_CURSOR!r}.")
    if (label.winfo_reqwidth(), label.winfo_reqheight()) != was:
        out.append(
            f"marking a tip changed the widget from {was} to "
            f"{(label.winfo_reqwidth(), label.winfo_reqheight())}. An "
            f"underline is drawn, not spaced: anything else moves every "
            f"gap registered around it.")

    held = len(tips._fonts)
    tips.bind(label, "rebound on a refresh")
    if len(tips._fonts) != held:
        out.append(
            "rebinding a tip derived a second font. The archive readings "
            "rebind on every tab select, and Tk keeps every named font it "
            "is given.")

    text = tk.Text(root)
    text.insert("1.0", "hello")
    text.tag_add("probe", "1.0", "1.5")
    tips.bind_tag(text, "probe", "a tip on a range")
    if not int(text.tag_cget("probe", "underline") or 0):
        out.append(
            "a tip bound to a Text RANGE left it unmarked. A Text draws "
            "what would otherwise be several widgets, and the tag is the "
            "only thing that can carry the underline.")
    label.destroy()
    text.destroy()
    return out


def _upgraded_line_marks_what_beats(tab):
    """An Upgraded line draws a beaten ceiling in the Mythic colour.

    Only the ceiling of the preset named, and only where the name ENDS
    the entry: `Nine` must not take the number before `Nine (Line of
    Justice)`. And the Mythic tag has to outrank the value tag already
    on that number, or the ceiling keeps its ordinary colour and nothing
    says the fragment beats anything.

    Returns a list of complaints.
    """
    from views.capture import MYTHIC_TAG

    out = []
    log = tab.capture_log
    line = ("[LIVE] Upgraded Set Slot IV +3. Highest Potential: "
            "10-89 Nine (Line of Justice), 9-87 Nine, 12-84 Amir")
    tab.log_upgrade_msg(line, "info", None, {"Nine"})
    row = int(log.index("end-2l").split(".")[0])

    def top(needle):
        col = line.index(needle)
        names = log.tag_names(f"{row}.{col}")
        return names[-1] if names else None

    if top("87 Nine") != MYTHIC_TAG:
        out.append(
            f"the ceiling of `Nine` in {line!r} is drawn by "
            f"{top('87 Nine')!r}, not {MYTHIC_TAG!r}: the Mythic tag has "
            f"to be created after the value tags to outrank them.")
    for needle in ("89 Nine", "84 Amir", "10-"):
        if MYTHIC_TAG in log.tag_names(f"{row}.{line.index(needle)}"):
            out.append(
                f"{needle.split()[0]!r} in {line!r} is marked Mythic; only "
                f"the ceiling of the preset named `Nine` beats its wearer.")
    return out


def _slot6_atk_filter_is_wired(tab):
    """The Slot VI ATK% filter: a checkbox, and under it the rest of its
    words with the spinbox after them.

    The second line is a frame in the checkbox's grid column, sticky E
    so it ends, spinbox and all, where the checkbox above ends, and
    taking row 2's own top pad, which is what lands it on that row's
    text. The spinbox is packed in that frame after the words, so
    nothing comes between them. All of it is geometry-manager options,
    readable without a window.

    The spinbox holds a TYPED value inside 0-100 -- from_/to bound its
    buttons and its wheel only -- and every value it holds reaches
    settings.json, where both readers of the filters take it from. The
    clamp's binding cannot be exercised headlessly, so the handler is
    called and the binding checked apart.

    Returns a list of complaints.
    """
    from views.capture import SLOT6_ATK_LABEL, SLOT6_ATK_LABEL_2
    from ui.utils.spinbox_clamp import commit_clamp
    from upgrade_log_filters import SLOT6_ATK_HEAL_ABOVE_KEY
    out = []
    spin, var = tab.slot6_atk_heal_spin, tab.slot6_atk_heal_var
    if spin is None or var is None:
        return ["the Capture tab built no Slot VI ATK% spinbox"]
    line = spin.master
    packed = line.pack_slaves()
    words = [w for w in packed if w.winfo_class() == "TLabel"]
    if (not words or words[0].cget("text") != SLOT6_ATK_LABEL_2
            or packed.index(words[0]) > packed.index(spin)
            or any(str(w.pack_info()["side"]) != "left" for w in packed)):
        out.append(f"the Slot VI ATK% spinbox is not packed left, after "
                   f"{SLOT6_ATK_LABEL_2!r} on the same line")
    elif not words[0].bind("<Button-1>"):
        out.append("a click on the Slot VI ATK% filter's second line "
                   "does nothing; one on its first toggles it")
    info = line.grid_info()
    if not info:
        return out + ["the Slot VI ATK% filter's second line is not gridded "
                      "in the options block"]
    frame, row, col = line.master, int(info["row"]), int(info["column"])
    first = frame.grid_slaves(row=row - 1, column=col)
    if not first or first[0].cget("text") != SLOT6_ATK_LABEL:
        out.append(f"no {SLOT6_ATK_LABEL!r} checkbox above the Slot VI "
                   f"ATK% filter's second line")
    if "e" not in str(info["sticky"]) or "w" in str(info["sticky"]):
        out.append(f"the Slot VI ATK% filter's second line is gridded "
                   f"sticky {info['sticky']!r}; E alone ends it where "
                   f"the checkbox above ends")
    beside = frame.grid_slaves(row=row, column=0)
    if beside and str(info["pady"]) != str(beside[0].grid_info()["pady"]):
        out.append(
            f"the Slot VI ATK% filter's second line takes pady "
            f"{info['pady']!r} where its row's checkboxes take "
            f"{beside[0].grid_info()['pady']!r}, so it sits off their line")
    if (float(spin.cget("from")), float(spin.cget("to"))) != (0, 100):
        out.append(f"the Slot VI ATK% spinbox runs {spin.cget('from')}-"
                   f"{spin.cget('to')}, not 0-100")
    bound = spin.bind()
    for seq in ("<Key-Return>", "<FocusOut>"):
        if seq not in bound:
            out.append(f"the Slot VI ATK% spinbox has no {seq} binding, so "
                       f"nothing clamps what is typed into it")

    sm = tab.context.settings_manager
    was = var.get()
    try:
        var.set(70)
        if sm.get(SLOT6_ATK_HEAL_ABOVE_KEY) != 70:
            out.append(f"the Slot VI ATK% spinbox at 70 saved "
                       f"{sm.get(SLOT6_ATK_HEAL_ABOVE_KEY)!r}")
        var.set(500)
        commit_clamp(spin, var, tab.colors, tab.root)
        if var.get() != 100 or sm.get(SLOT6_ATK_HEAL_ABOVE_KEY) != 100:
            out.append(f"500 typed into the Slot VI ATK% spinbox commits "
                       f"as {var.get()!r} and saves "
                       f"{sm.get(SLOT6_ATK_HEAL_ABOVE_KEY)!r}, not 100")
    finally:
        var.set(was)
    return out


def _log_filter_answers_are_per_slot(tab):
    """The Memory Fragments tab keeps one filter answer per main stat AND
    slot, for the whole refresh.

    The Slot VI ATK% filter reads the slot, so an answer cached per main
    stat alone hands slot VI whatever the first ATK% fragment scored got
    -- a healer's preset shown for a slot VI ATK% fragment because a
    slot IV one was scored first, or hidden from a slot IV one the other
    way round. Nothing fails; the Highest columns are just wrong for
    one slot.

    Returns a list of complaints.
    """
    import ui.tabs.inventory_tab as inv
    from upgrade_log_filters import SLOT6_ATK_HEAL_FILTER

    class _Healer:
        def get(self, _res_id, field):
            return {"atk_def_split": 0,
                    "shielding_healing_weight": 100}.get(field)

    def fragment(slot):
        return SimpleNamespace(main_stat=SimpleNamespace(name="ATK%"),
                               slot_num=slot)

    ctx, sm = tab.context, tab.context.settings_manager
    before = (tab.inv_use_log_filters_var.get(), inv.selected_log_presets,
              ctx.optimizer_settings_manager, sm.get(SLOT6_ATK_HEAL_FILTER))
    out = []
    try:
        tab.inv_use_log_filters_var.set(True)
        sm.set(SLOT6_ATK_HEAL_FILTER, True)
        inv.selected_log_presets = lambda *_managers: {"Healer": [1]}
        ctx.optimizer_settings_manager = _Healer()
        for first, second in ((4, 6), (6, 4)):
            allowed = tab._log_filtered_preset_names()
            got = {slot: "Healer" in allowed(fragment(slot))
                   for slot in (first, second)}
            if got != {4: True, 6: False}:
                out.append(
                    f"asked slot {first} first, a healer's preset is "
                    f"{'kept' if got[4] else 'dropped'} for an ATK% "
                    f"fragment in slot IV and "
                    f"{'kept' if got[6] else 'dropped'} for one in slot "
                    f"VI. The Slot VI ATK% filter drops it from slot VI "
                    f"only, so the answers are cached per main stat AND "
                    f"slot -- see `_log_filtered_preset_names`.")
    finally:
        tab.inv_use_log_filters_var.set(before[0])
        inv.selected_log_presets = before[1]
        ctx.optimizer_settings_manager = before[2]
        sm.set(SLOT6_ATK_HEAL_FILTER, before[3])
    return out


def _capture_hand_offs_never_wait(tab):
    """Another thread hands the Capture tab a line without waiting.

    The capture's reader thread passes every line, the status and the
    region to this tab. tkinter hands a Tk call made from another
    thread to the UI thread and WAITS for it -- `root.after` included
    -- so a reader that scheduled its lines sat behind every snapshot
    reload, a second at a time, reading nothing off the proxy's pipe:
    lines arrived seconds late and the proxy itself could stall once
    the pipe filled. Nothing failed; the log was just slow.

    So the UI thread is held here while a worker hands over all three,
    and the worker must be done long before it is free. Held OUTSIDE
    the event loop, which a Tk call from another thread waits on just
    the same -- a second, and then it raises -- without running every
    other timer the tabs have pending. Then the tab's own drain has to
    write the line.

    Returns a list of complaints.
    """
    import threading
    import time as _time

    out = []
    took = {}
    held = 0.5

    def worker():
        start = _time.perf_counter()
        tab.capture_log_msg("[LIVE] handed over from another thread", "info")
        tab.set_capture_status("handed over from another thread")
        tab.set_detected_region(None)
        took["secs"] = _time.perf_counter() - start

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    _time.sleep(held)
    thread.join(timeout=3)
    secs = took.get("secs")
    if secs is None or secs > held / 2:
        out.append(
            f"handing the Capture tab a line from another thread took "
            f"{secs if secs is None else round(secs, 2)}s while the UI "
            f"thread was held for {held}s. The capture's reader waits "
            f"like that behind every reload, and stops reading the "
            f"proxy's pipe while it does.")
    tab.drain_inbox()
    last = tab.capture_log.get("end-2l linestart", "end-1c").strip()
    if last != "[LIVE] handed over from another thread":
        out.append(f"after the drain the log's last line reads {last!r}, "
                   f"not the line handed over.")
    if str(tab.capture_status_label.cget("text")) != \
            "handed over from another thread":
        out.append("after the drain the status readout was not the one "
                   "handed over.")
    return out


def _rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def _tab_bar(notebook, page):
    """(colour, width) of the bar `page`'s tab carries, or None."""
    name = notebook.tab(page, "image")
    name = name[0] if isinstance(name, tuple) else name
    if not name:
        return None
    pixel = notebook.tk.splitlist(notebook.tk.call(name, "get", 0, 0))
    return (tuple(int(v) for v in pixel),
            int(notebook.tk.call("image", "width", name)))


def _a_thread_marks_through_the_inbox(tab):
    """A startup job's `[X]` line marks the tab without touching Tk.

    `OptimizerGUI._background_say` runs on the archiver's and the stats
    history's threads. Calling `root.after` there raises `RuntimeError`
    in the thread before `mainloop` runs -- and both jobs start during
    startup -- and inside it makes the thread wait on the UI thread.
    The mark goes through the Capture tab's inbox instead, raised by
    the UI thread's next `drain_inbox`. No mainloop runs here, which is
    the startup case.

    Returns a list of complaints.
    """
    import threading
    from types import SimpleNamespace
    import czn_optimizer_gui as gui

    out = []
    alert = getattr(tab, "_alert", None)
    if alert is None:
        return out
    alert.clear()
    tab._title_pending = False
    win = SimpleNamespace(capture_tab_instance=tab, root=tab.root)
    say = gui.OptimizerGUI._background_say.__get__(win)
    raised = []

    def job():
        try:
            say("[X] boom")
        except Exception as e:      # what the thread would die of
            raised.append(e)

    # The line goes back out afterwards: later parts read the log from
    # its first line.
    start = tab.capture_log.index("end-1c")
    worker = threading.Thread(target=job)
    worker.start()
    worker.join(10)
    if raised:
        out.append(
            f"`_background_say` raised {type(raised[0]).__name__} on a "
            f"worker thread before the main loop ran: {raised[0]}. A "
            f"thread must not call into Tk, `root.after` included "
            f"(docs/ui_runtime.md); the failure mark goes through the "
            f"Capture tab's inbox.")
    tab.drain_inbox()
    if not (alert.showing or tab._title_pending
            or tab._title_blink is not None):
        out.append(
            "an `[X]` line from a worker thread did not mark the Capture "
            "tab once the UI thread drained its inbox. A startup job's "
            "abort then reaches only a user who happens to read the log.")
    tab.capture_log.delete(start, "end-1c")
    alert.clear()
    tab._stop_title_blink()
    tab._title_pending = False
    return out


def _the_failure_mark_lights_and_clears(tab):
    """The tab's mark goes up on a failure and comes off when read.

    Every way this breaks is silent. A bar not drawn in the alert
    colour says nothing; a blink whose `after` is never cancelled keeps
    firing at a widget that has gone; a mark that does not clear on
    opening the tab is one the user learns to ignore.

    Returns a list of complaints.
    """
    import tkinter as tk
    from tkinter import ttk

    out = []
    alert = getattr(tab, "_alert", None)
    if alert is None:
        return ["the Capture tab built no `_alert`, so a background "
                "failure has no way to reach a user on another tab."]

    if alert.showing:
        out.append("the mark was already showing before anything failed.")

    # On the tab already: nowhere to bring anyone, and no tab change
    # coming to take a mark back off again.
    notebook = alert.notebook
    if str(tab.frame) not in notebook.tabs():
        notebook.add(tab.frame, text="Capture")
    was = notebook.select()
    notebook.select(tab.frame)
    tab._title_pending = False
    tab.flag_failure()
    if alert.showing:
        out.append(
            "a failure marked the tab the user is already reading. Nothing "
            "brings them anywhere, and `<<NotebookTabChanged>>` does not "
            "fire for the tab already selected -- so the mark blinks until "
            "they leave and come back.")
    if tab._title_blink is None:
        out.append(
            "on the tab already, nothing pulsed at all: the mark is not "
            "raised there, so the title is the only thing left to say "
            "which panel spoke.")
    tab._stop_title_blink()

    # Somewhere ELSE to be. The harness builds tabs without adding them
    # all, so restoring the previous selection can leave this one still
    # showing -- and then the off-tab case is never exercised.
    elsewhere = ttk.Frame(notebook)
    notebook.add(elsewhere, text="elsewhere")
    notebook.select(elsewhere)
    tab._title_pending = False

    tab.flag_failure()
    if not alert.showing:
        out.append(
            "`flag_failure` did not raise the mark. A failure that reports "
            "only into the Capture Log reaches nobody who is on another "
            "tab, which is everybody while a background task runs.")
    if tab._title_blink is not None:
        out.append(
            "the title's pulse started while the user was on another tab. "
            "It runs out after a few seconds, so it is spent before the "
            "mark has brought anyone over to see it.")
    if not tab._title_pending:
        out.append(
            "nothing held the title's pulse for the user's arrival, so "
            "opening the tab clears the mark and says nothing more.")
    was = alert._after
    tab.flag_failure()
    if alert._after != was:
        out.append(
            "a second failure started a second blink, so two `after` "
            "chains now drive one mark and only one can be cancelled.")
    # As the failure left it, then the blink's other half and back.
    # `_show` rather than `_tick`, which would start a second chain.
    lit = _tab_bar(notebook, tab.frame)
    alert._show(False)
    dark = _tab_bar(notebook, tab.frame)
    alert._show(True)
    red = _rgb(alert.colour)
    if lit is None or lit[0] != red:
        out.append(
            f"a failure did not draw the tab's bar in the alert colour "
            f"(the bar reads {lit!r}). The mark IS the bar: without it, "
            f"nothing on the tab says anything failed.")
    if dark is None or dark[0] == red:
        out.append(
            f"the blink's dark half left the bar in the alert colour "
            f"({dark!r}), so the mark does not blink.")
    if lit and dark and lit[1] != dark[1]:
        out.append(
            f"the bar is {lit[1]}px wide lit and {dark[1]}px dark, so the "
            f"whole tab strip shuffles twice a second while it blinks.")
    if tab._log_frame.cget("style") not in ("TLabelframe",
                                            "Alert.TLabelframe"):
        out.append(
            f"the log frame carries style {tab._log_frame.cget('style')!r}, "
            f"which the blink neither sets nor restores.")

    alert.clear()
    if alert.showing or alert._after is not None:
        out.append(
            "`clear` left the blink running. Its `after` fires at a widget "
            "that may be gone by then.")
    cleared = _tab_bar(notebook, tab.frame)
    group = _rgb(alert.bars.bar_colour(tab.frame) or "#000000")
    if cleared is None or cleared[0] == red or cleared[0] != group:
        out.append(
            f"after `clear` the tab's bar reads {cleared!r}, not its "
            f"group's colour {group!r}: the mark stays up, or the tab "
            f"loses its bar, for the rest of the session.")
    tab._stop_title_blink()
    if tab._title_blink is not None:
        out.append("`_stop_title_blink` left its `after` pending.")
    if tab._log_frame.cget("style") != "TLabelframe":
        out.append(
            "the log frame kept the alert style after its blink stopped, "
            "so the title stays red for the rest of the session.")
    try:
        notebook.forget(elsewhere)
        if was:
            notebook.select(was)
    except tk.TclError:
        pass
    return out


def _archive_size_carries_its_tooltip(tab):
    """The archive reading says on hover what the figure does not.

    `Archive: 1.3 MB` is the file on disk; what it HOLDS is the number
    that decides whether deleting it is worth anything, and that only
    fits on hover. A tooltip that was never bound looks exactly like
    one nobody hovered.

    Returns a list of complaints.
    """
    out = []
    label = getattr(tab, "_archive_size_label", None)
    if label is None:
        return ["the Setup tab has no `_archive_size_label` to hover."]
    if not label.bind("<Enter>"):
        out.append(
            "the archive size reading has no `<Enter>` binding, so its "
            "tooltip never appears. The figure on its own does not say "
            "how much history the archive holds.")
    held = getattr(tab, "_archive_held", None)
    if not isinstance(held, tuple) or len(held) != 2:
        out.append(
            f"`_archive_held` is {held!r}, not the (count, bytes) pair the "
            f"tooltip and the delete confirmation both read.")
    return out


def _archive_count_stays_off_the_ui_thread(tab):
    """The archive's contents are counted on a worker, once per file.

    Listing a `.tar.xz` decompresses the whole of it, and the Setup tab
    asks on every visit. On the UI thread that is a freeze of most of a
    second on each switch to the tab, growing with the archive, and the
    freeze is the only symptom.

    `archive.contents` is replaced for the duration, so no real archive
    is read. Returns a list of complaints.
    """
    import threading
    import time
    from capture import archive

    out = []
    folder = Path(tempfile.mkdtemp())
    (folder / archive.ARCHIVE_NAME).write_bytes(b"never read")
    calls = []
    real = archive.contents

    def counted(_where):
        calls.append(threading.get_ident())
        return [("memory_fragments_1.json", 10), ("websocket_debug_1.jsonl",
                                                  20)]

    was = tab.context.capture_manager
    tab.context.capture_manager = SimpleNamespace(output_folder=folder)
    archive.contents = counted
    try:
        tab._refresh_archive_sizes()
        # The same file again, as a second visit to the tab: no second
        # count.
        tab._refresh_archive_sizes()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            box = tab._archive_box
            if box is None or "held" in box or "error" in box:
                break
            time.sleep(0.01)
        tab._take_archive_count()
        if threading.get_ident() in calls:
            out.append(
                "the Setup tab counted the capture archive on the UI "
                "thread. Listing a .tar.xz decompresses all of it, so "
                "every switch to the tab freezes the window for as long "
                "as that takes. See `SetupTab._count_archive`.")
        if len(calls) != 1:
            out.append(
                f"the archive was counted {len(calls)} times for two "
                f"visits to one unchanged file, not once. The count is "
                f"kept against the file's size and modification time.")
        tip = tab._archive_tip_text()
        if "2 archived captures" not in tip:
            out.append(
                f"once the count is in, the archive's tip reads {tip!r} "
                f"rather than the two captures it holds.")
    finally:
        archive.contents = real
        tab.context.capture_manager = was
        tab._refresh_archive_sizes()
        shutil.rmtree(folder, ignore_errors=True)
    return out


def _messagebox_defaults_name_their_own_buttons():
    """A dialog's `default` has to be one of the buttons it draws.

    `askyesno(..., default="cancel")` passes every check the repo has:
    it imports, it builds, and it raises `TclError` the first time a
    user presses the button that opens it. Scanned rather than called,
    because calling one would put a modal dialog on the maintainer's
    screen.
    """
    out = []
    seen = 0
    for path in sorted((SOURCE_ROOT / "ui").rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8",
                                            errors="replace"))
        except SyntaxError as exc:
            out.append(f"{path.name} will not parse: {exc}")
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "messagebox"):
                continue
            want = MESSAGEBOX_BUTTONS.get(func.attr)
            if want is None:
                continue
            for keyword in node.keywords:
                if keyword.arg != "default":
                    continue
                seen += 1
                chosen = _default_word(keyword.value)
                if chosen and chosen not in want:
                    out.append(
                        f"{path.name}:{node.lineno} calls {func.attr} with "
                        f"default={chosen!r}, which is not one of the "
                        f"buttons it draws ({sorted(want)}). Tk raises "
                        f"`invalid default button` when the dialog opens, "
                        f"so nothing sees this until a user clicks.")
    if not seen:
        out.append(
            "no `messagebox` call under `ui/` passes a `default`, so this "
            "checked nothing. A check that cannot fail is not watching "
            "anything.")
    return out


def _when_shown_wants_its_own_tab(root):
    """`BaseTab.when_shown` calls `on_shown` only when its own tab is
    the one selected and `on_left` otherwise, a notebook left with none
    selected included; `is_hidden` counts that notebook as showing it.

    On a notebook of its own, so no tab's handler runs with it. Each
    switch is handled at once, as `_hidden_tab_catches_up` handles one.

    Returns a list of complaints.
    """
    from tkinter import ttk
    from ui.base_tab import BaseTab

    class Probe(BaseTab):
        def setup_ui(self):
            pass

    notebook = ttk.Notebook(root)
    out = []
    try:
        probe = Probe(notebook, SimpleNamespace(notebook=notebook))
        other = ttk.Frame(notebook)
        calls = []
        probe.when_shown(lambda: calls.append("shown"),
                         on_left=lambda: calls.append("left"))
        if probe.is_hidden():
            out.append("BaseTab.is_hidden counts a notebook with no tab "
                       "yet as showing another. A tab built on its own "
                       "would skip its drawing for good.")

        def switch(to):
            if to is None:
                for page in notebook.tabs():
                    notebook.forget(page)
            else:
                notebook.select(to)
            before = len(calls)
            notebook.event_generate("<<NotebookTabChanged>>")
            return calls[before:], probe.is_hidden()

        notebook.add(probe.frame, text="Probe")
        notebook.add(other, text="Other")
        steps = (("another tab", other, ["left"], True),
                 ("its own tab", probe.frame, ["shown"], False),
                 ("no tab", None, ["left"], False))
        for what, to, want, hidden in steps:
            got, is_hidden = switch(to)
            if got != want:
                out.append(
                    f"a switch to {what} called back {got}, not {want}. "
                    f"A tab's catch-up would run behind another tab, or "
                    f"never run when it is shown.")
            if is_hidden != hidden:
                out.append(f"with {what} selected, is_hidden() says "
                           f"{is_hidden}, not {hidden}.")
    finally:
        notebook.destroy()
    return out


def _scrollbars_pack_before_their_lists(built):
    """A scrollbar packed against the far side from a list that expands
    is packed before it (`docs/ui_runtime.md`). Read off the packing
    order, which is all that decides it: the list squeezes the scrollbar
    out only where its panel is narrower than it asks, which a check
    cannot count on finding.

    Returns a list of complaints.
    """
    from tkinter import ttk

    def walk(widget):
        yield widget
        for child in widget.winfo_children():
            yield from walk(child)

    out = []
    seen = 0
    for name, tab in built.items():
        for bar in walk(tab.frame):
            if not isinstance(bar, ttk.Scrollbar) \
                    or bar.winfo_manager() != "pack" \
                    or str(bar.cget("orient")) != "vertical" \
                    or str(bar.pack_info().get("side")) != "right":
                continue
            slaves = bar.master.pack_slaves()
            for other in slaves:
                info = other.pack_info()
                if str(info.get("side")) != "left" \
                        or not bar.tk.getboolean(info.get("expand", 0)):
                    continue
                seen += 1
                if slaves.index(other) < slaves.index(bar):
                    out.append(
                        f"{name}: the {other.winfo_class()} at {other} is "
                        f"packed before the scrollbar beside it. Pack "
                        f"hands out room in that order, so a list wider "
                        f"than its panel -- a narrower window, another "
                        f"scale -- takes the scrollbar's width too and "
                        f"the scrollbar is not drawn. Pack the scrollbar "
                        f"first.")
    if not seen:
        out.append(
            "no scrollbar packed beside an expanding list was found, so "
            "this checked nothing.")
    return out


def _start_capture_waits_for_the_probe(tab):
    """Start Capture is disabled until the prerequisite probe says the
    capture can start, and the probe's lookup retries until the game
    servers answer.

    What fails quietly: a button enabled at build lets a capture start
    while the probe still runs, and the probe then removes the capture's
    fresh hosts redirect or refills the addresses its addon routes on --
    a capture that records nothing, with no error. And a lookup that
    gives up locks the button until a restart. The build runs no event
    loop, so the probe's `after(500)` never fires here: the button is as
    the build left it, and the poll and the retry loop are driven by
    hand, with `time.sleep` recorded rather than slept.

    Returns a list of complaints.
    """
    import tkinter as tk
    import ui.tabs.capture_tab as ct

    out = []
    button = tab.capture_start_btn
    if str(button.cget("state")) != tk.DISABLED:
        out.append(
            "Start Capture is enabled when the Capture tab is built, before "
            "the prerequisite probe has run: a capture started then has "
            "its hosts redirect removed by the probe.")
    try:
        tab._prereq_result = False
        tab._poll_capture_prerequisites()
        if str(button.cget("state")) != tk.DISABLED:
            out.append("Start Capture unlocks after a probe that found the "
                       "capture cannot start.")
        tab._prereq_result = True
        tab._poll_capture_prerequisites()
        if str(button.cget("state")) != tk.NORMAL:
            out.append("Start Capture stays locked after a probe that found "
                       "everything in place.")
    finally:
        button.config(state=tk.DISABLED)
        tab._prereq_result = None

    class _Manager:
        """Fails `fail` lookups, then answers."""

        def __init__(self, fail):
            self.left = fail
            self.game_server_ips = {}

        def resolve_game_server(self):
            if self.left:
                self.left -= 1
                self.game_server_ips = {}
            else:
                self.game_server_ips = {"game.example": "203.0.113.1"}

    lines, waits = [], []
    fail = len(ct.RESOLVE_RETRY_DELAYS) + 3
    context, real_sleep = tab.context, ct.time.sleep
    real_manager = context.capture_manager
    try:
        context.capture_manager = _Manager(fail)
        tab.capture_log_msg = lambda msg, tag=None, stamp=None: lines.append(
            (msg, tag))
        ct.time.sleep = waits.append
        ips = tab._resolve_with_retries()
    finally:
        ct.time.sleep = real_sleep
        context.capture_manager = real_manager
        del tab.capture_log_msg
    expected = (list(ct.RESOLVE_RETRY_DELAYS)
                + [ct.RESOLVE_RETRY_EVERY] * (fail - len(ct.RESOLVE_RETRY_DELAYS)))
    if waits != expected:
        out.append(f"After {fail} failed lookups the probe waited {waits}, "
                   f"not {expected}: `RESOLVE_RETRY_DELAYS`, then every "
                   f"`RESOLVE_RETRY_EVERY` seconds.")
    if ips != {"game.example": "203.0.113.1"}:
        out.append(f"The retried lookup returned {ips}, not the address the "
                   f"servers gave once they answered.")
    retries = [m for m, _t in lines if m.startswith("[!] Could not resolve")]
    gave_up = [m for m, _t in lines if m == "[X] Could not resolve game servers"]
    if len(retries) != len(ct.RESOLVE_RETRY_DELAYS) or len(gave_up) != 1:
        out.append(f"The probe logged {len(retries)} retries and "
                   f"{len(gave_up)} final failures over {fail} failed "
                   f"lookups: one line per listed wait, then one saying it "
                   f"keeps trying. {lines}")
    if not lines or lines[-1][0] != "[OK] Game servers resolved":
        out.append("The probe did not log the servers resolving after its "
                   "retries.")
    return out


def run():
    failures = []
    add_source_to_path()

    failures.extend(_every_popup_closes_on_escape())
    failures.extend(_breakdown_text_stays_ascii())

    if not _make_checkbox_forces_its_window():
        failures.append(
            "make_checkbox no longer calls winfo_id(). Tk defers creating "
            "a widget's window until it is mapped, and a tk.Checkbutton's "
            "is erased to the system default before Tk paints it -- so "
            "every checkbox grid flashes light grey the first time its tab "
            "is shown. The call looks like dead code and is not."
        )

    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except Exception as e:                    # no display, headless CI
        raise Skip(f"Tk will not start here ({type(e).__name__})") from e

    work = Path(tempfile.mkdtemp())
    try:
        root.withdraw()
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        live = SOURCE_ROOT / "settings"
        if live.exists():
            shutil.copytree(live, work / "settings")

        import czn_optimizer_gui as gui
        # The app's own styles, so the geometry measured below is what
        # the app draws -- its row heights, its borderless panels. Built
        # on the theme alone, every panel grows a border the app has
        # not, and a fit read here is wrong by that much.
        gui.OptimizerGUI.configure_styles(SimpleNamespace(
            style=style, colors=dict(gui.COLORS)))
        complaint = _scrolled_text_packs_the_pair(root, dict(gui.COLORS))
        if complaint:
            failures.append(complaint)
        failures.extend(_tooltip_columns_align(root, dict(gui.COLORS)))
        failures.extend(_title_bar_takes_its_colours(root))
        import ui.tabs as tabs_pkg
        from ui.context import AppContext
        from optimizer.optimizer import GearOptimizer
        import preset_manager
        import character_preset_manager
        import optimizer_settings_manager
        import settings_manager
        import log_presets_manager
        import checklist_manager
        from config import AppConfig

        optimizer = GearOptimizer()
        snap = newest_snapshot()
        if snap:
            optimizer.load_data(snap)
        else:
            # Construction still gets checked without data -- a name
            # deleted from under a `setup_ui` raises either way. Every
            # assertion ABOUT a row does not: with no captured data the
            # tabs build empty, zero rows satisfy every claim made about
            # them, and this reports the same `ok` as a full run.
            note("no snapshot in Vribbels/snapshots/, so the tabs built "
                 "empty: construction was checked, nothing about rows "
                 "was")

        def _load(cls):
            m = cls(work)
            m.load()
            return m

        sm = _load(settings_manager.SettingsManager)
        ctx = AppContext(
            root=root, notebook=None, optimizer=optimizer,
            capture_manager=None, config=AppConfig(sm),
            colors=dict(gui.COLORS), style=style,
            load_data_callback=None, refresh_callback=None,
            inventory_tab=None, heroes_tab=None, scoring_tab=None,
            optimizer_tab=None,
            preset_manager=_load(preset_manager.PresetManager),
            character_preset_manager=_load(
                character_preset_manager.CharacterPresetManager),
                settings_manager=sm,
            optimizer_settings_manager=_load(
                optimizer_settings_manager.OptimizerSettingsManager),
            log_presets_manager=_load(log_presets_manager.LogPresetsManager),
            # The Checklist's own store. Without it the tab still
            # builds -- every reader of it is guarded -- and the
            # floor clock and the currency ledger are never reached,
            # so the checks below would pass over both.
            checklist_manager=_load(checklist_manager.ChecklistManager),
            recompute_upgrade_line_callback=None,
        )

        notebook = ttk.Notebook(root)
        ctx.notebook = notebook
        # As the app does before its tabs: the Capture tab's failure
        # mark blinks its bar, and has none to blink without these.
        from ui.utils.tab_bars import TabBars
        TabBars(notebook, dict(gui.COLORS))
        built = {}
        for attr in TAB_ATTRS:
            cls = getattr(tabs_pkg, attr, None)
            if cls is None:
                failures.append(f"{attr} is not exported from ui.tabs")
                continue
            try:
                built[attr] = cls(notebook, ctx)
            except Exception as e:
                failures.append(
                    f"{attr} raised while building: "
                    f"{type(e).__name__}: {e}"
                )

        failures.extend(_scrollbars_pack_before_their_lists(built))
        failures.extend(_when_shown_wants_its_own_tab(root))
        if "OptimizerTab" in built:
            failures.extend(_a_tooltip_marks_what_it_is_bound_to(root))
            failures.extend(
                _the_failure_mark_lights_and_clears(built["CaptureTab"]))
            failures.extend(
                _a_thread_marks_through_the_inbox(built["CaptureTab"]))
            failures.extend(_messagebox_defaults_name_their_own_buttons())
            failures.extend(_archive_size_carries_its_tooltip(
                built["SetupTab"]))
            failures.extend(
                _follow_switch_sits_at_the_foot(built["SetupTab"]))
            failures.extend(_archive_count_stays_off_the_ui_thread(
                built["SetupTab"]))
            failures.extend(_percent_fields_are_clamped(built["OptimizerTab"]))
            failures.extend(
                _level_stepper_offers_auto(built["OptimizerTab"]))
            failures.extend(
                _p7_fill_says_auto_where_priced(built["OptimizerTab"]))
            failures.extend(
                _optimizer_lists_missing_when_shown(built["OptimizerTab"]))
            failures.extend(
                _order_mode_ranks_the_roster(built["OptimizerTab"]))
            failures.extend(
                _exclude_keeps_a_row_when_empty(built["OptimizerTab"]))
            failures.extend(
                _own_fragments_read_green(built["OptimizerTab"]))
            failures.extend(
                _conditional_rows_swap(built["OptimizerTab"]))
        failures.extend(_all_none_panels_carry_no_left_padding(built))
        failures.extend(_character_card_lines_fit())
        if "ScoringTab" in built:
            failures.extend(_weight_fields_are_clamped(built["ScoringTab"]))
        if "HeroesTab" in built:
            failures.extend(
                _combatant_selection_survives_a_rebuild(built["HeroesTab"]))
            failures.extend(
                _show_missing_adds_rather_than_replaces(built["HeroesTab"]))
            failures.extend(
                _hero_columns_line_up(built["HeroesTab"]))
            failures.extend(
                _gear_cells_take_the_stated_width(built["HeroesTab"]))
            failures.extend(
                _node_lines_carry_the_games_words(built["HeroesTab"]))
            failures.extend(
                _an_unequipped_combatant_shows_its_stats(built["HeroesTab"]))
            failures.extend(
                _a_set_only_the_client_names_shows_by_it(built["HeroesTab"]))
        failures.extend(_popup_sample_drives_its_own_width(root))
        if "MaterialsTab" in built:
            failures.extend(
                _materials_rows_each_register(built["MaterialsTab"]))
            failures.extend(
                _materials_figures_fit(built["MaterialsTab"]))
            failures.extend(
                _materials_catches_up_when_shown(built["MaterialsTab"]))
        if "SetupTab" in built:
            failures.extend(_restore_dialog_frames_follow_the_rules(
                built["SetupTab"], root))
            failures.extend(
                _setup_columns_hold_their_shape(built["SetupTab"]))
            failures.extend(_share_panel_lines_up(built["SetupTab"]))
            failures.extend(
                _certificate_note_crosses_the_divide(built["SetupTab"]))
        if "ChecklistTab" in built:
            failures.extend(
                _checklist_columns_come_first(built["ChecklistTab"]))
            failures.extend(
                _checklist_redraw_replaces_nothing(built["ChecklistTab"]))
            failures.extend(
                _checklist_records_while_hidden(built["ChecklistTab"]))
            failures.extend(
                _checklist_reserve_follows_readings(built["ChecklistTab"]))
            failures.extend(
                _checklist_module_rows_take_the_middle(built["ChecklistTab"]))
            failures.extend(
                _checklist_prices_apart_take_the_middle(
                    built["ChecklistTab"]))
            failures.extend(
                _checklist_block_is_tall_enough(built["ChecklistTab"]))
            failures.extend(
                _a_shut_seasonal_shop_keeps_its_width(built["ChecklistTab"]))
            failures.extend(
                _a_seasonal_tick_outlives_its_season(built["ChecklistTab"]))
            failures.extend(
                _checklist_short_names_keep_their_tip(built["ChecklistTab"]))
            failures.extend(
                _checklist_recalls_a_finished_streak(
                    built["ChecklistTab"]))
            failures.extend(
                _checklist_blinks_while_due(built["ChecklistTab"]))
            failures.extend(
                _checklist_heading_totals_are_marked(
                    built["ChecklistTab"]))
            failures.extend(
                _checklist_rows_are_all_drawn(built["ChecklistTab"]))
            failures.extend(
                _the_checklist_fits_its_window(built["ChecklistTab"]))
            failures.extend(
                _a_marked_shop_heading_has_something_to_say(
                    built["ChecklistTab"]))
            failures.extend(
                _a_wheel_over_a_checkbox_scrolls_its_column(
                    built["ChecklistTab"]))
            failures.extend(_countdowns_line_up(built["ChecklistTab"]))
            failures.extend(_finished_boxes_ask_only_where_it_is_open(
                built["ChecklistTab"]))
            # Last: it refreshes the tab, and a refresh retires the
            # `Finished?` answers the sub-checks above leave behind.
            failures.extend(
                _expiring_items_fit_under_the_columns(built["ChecklistTab"]))
        if "InventoryTab" in built:
            failures.extend(_units_rows_read(built["InventoryTab"]))
            failures.extend(
                _level_filter_keeps_one_level(built["InventoryTab"]))
            failures.extend(
                _set_filters_redraw_replaces_nothing(built["InventoryTab"]))
            failures.extend(
                _a_set_only_the_client_names_is_listed(built["InventoryTab"]))
            failures.extend(
                _inventory_catches_up_when_shown(built["InventoryTab"]))
            failures.extend(
                _potential_columns_take_the_middle_80(built["InventoryTab"]))
            failures.extend(
                _bands_left_over_are_finished_later(built["InventoryTab"]))
            failures.extend(
                _every_column_sorts_by_itself(built["InventoryTab"]))
            failures.extend(_assigned_only_steps_aside_for_log_settings(
                built["InventoryTab"]))
            failures.extend(
                _log_filter_answers_are_per_slot(built["InventoryTab"]))
        if "DisasterTab" in built:
            failures.extend(
                _disaster_pages_move_when_finished(built["DisasterTab"]))
            failures.extend(_disaster_rows_light(built["DisasterTab"]))
        if "EpioneTab" in built:
            failures.extend(_epione_marks_and_advises(built["EpioneTab"]))
        if "GachaHistoryTab" in built:
            failures.extend(
                _gacha_history_draws_its_rows(built["GachaHistoryTab"]))
            failures.extend(
                _standings_lists_fit(built["GachaHistoryTab"]))
            failures.extend(
                _rift_divisions_take_their_colours(built["GachaHistoryTab"]))
            failures.extend(
                _offensive_stars_carry_their_tip(built["GachaHistoryTab"]))
        if "CaptureTab" in built:
            # First, while the button is as the build left it.
            failures.extend(
                _start_capture_waits_for_the_probe(built["CaptureTab"]))
            failures.extend(
                _capture_log_colours_its_values(built["CaptureTab"]))
            failures.extend(_capture_log_is_capped(built["CaptureTab"]))
            failures.extend(_capture_log_find_marks_all(built["CaptureTab"]))
            failures.extend(_a_rewrite_keeps_its_timing(built["CaptureTab"]))
            failures.extend(
                _log_preset_columns_leave_the_gap(built["CaptureTab"]))
            failures.extend(
                _log_presets_redraw_replaces_nothing(built["CaptureTab"]))
            failures.extend(
                _log_presets_keep_through_a_new_width(built["CaptureTab"]))
            failures.extend(
                _capture_hand_offs_never_wait(built["CaptureTab"]))
            failures.extend(
                _upgraded_line_marks_what_beats(built["CaptureTab"]))
            failures.extend(_slot6_atk_filter_is_wired(built["CaptureTab"]))
    finally:
        destroy_root(root)
        shutil.rmtree(work, ignore_errors=True)

    return failures


# What this check must catch, for `checks/faults.py`.
RESTORE = "ui.tabs.setup_tab:SetupTab._build_restore"
FAULTS = [
    ("a worker's failure mark through root.after",
     "czn_optimizer_gui:OptimizerGUI._background_say",
     'self.capture_tab_instance._inbox.put(("flag", None))',
     "self.root.after(0, self.capture_tab_instance.flag_failure)",
     "on a worker thread before the main loop ran"),
    ("the inbox ignoring a flag", "ui.tabs.capture_tab:CaptureTab.drain_inbox",
     '            elif kind == "flag":\n                self.flag_failure()\n',
     "", "did not mark the Capture tab"),
    ("the failure mark dark when it goes up",
     "ui.utils.alert:TabAlert.raise_alert", "self._schedule()",
     "self._tick()", "in the alert colour"),
    ("the failure mark left up by clear", "ui.utils.alert:TabAlert._unmark",
     "self._show(False)", "pass", "not its group's colour"),
    ("the switch's column at its content's height", RESTORE,
     "second.pack(side=tk.LEFT, anchor=tk.NW, fill=tk.Y,",
     "second.pack(side=tk.LEFT, anchor=tk.NW,",
     "it has floated up from the foot"),
    ("the switch packed under Window Size", RESTORE,
     "follow.pack(side=tk.BOTTOM, anchor=tk.SW,", "follow.pack(anchor=tk.NW,",
     "it has floated up from the foot"),
    ("the switch's lines centred", RESTORE,
     "text=FOLLOW_TEXT, justify=tk.LEFT,", "text=FOLLOW_TEXT,",
     "not flush left"),
    ("an unequipped combatant's stats left out",
     "ui.tabs.heroes_tab:HeroesTab.show_hero_details",
     "if char_info is not None:\n            stat_values =",
     "if gear:\n            stat_values =", "wearing no Memory Fragments"),
    ("the gap between gear cells taken off the left column",
     "ui.tabs.heroes_tab:HeroesTab._pin_gear_cells",
     "int(cell_w) + sum(px(_gear_col_padx(column)))", "int(cell_w)",
     "not GEAR_CELL_W's"),
    ("a set only the client names taken for flex",
     "views.heroes:sets_text",
     "pieces = set_pieces(sid)",
     "pieces = (__import__('game_data').SETS.get(sid) or {}).get('pieces')",
     "which only the client names"),
    ("a set only the client names left off the Sets filter",
     "ui.tabs.inventory_tab:InventoryTab.populate_set_filters",
     "for sid in named_sets()}", "for sid in __import__('game_data').SETS}",
     "named only by the client"),
    ("a price apart drawn after two spaces",
     "ui.tabs.checklist_tab:_insert_value",
     "or str(tag).startswith(MIDDLE_STOP_PREFIX) for tag in line)",
     "or False for tag in line)", "each reach their column through a tab"),
    ("a price apart in no colour of its shop's",
     "views.checklist:_shop_rows",
     "(apart[key], colour) if key in apart else None",
     "(apart[key], None) if key in apart else None",
     "not its shop heading's"),
    ("the gacha sheet's second column set past its first alone",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._overall_layout",
     "start = max(start, room - right_width)", "pass",
     "its measured width short of"),
    ("the Card Skin Packs' records right under the Prism Module's",
     "views.gacha_history:_paired",
     "first = max(len(top), len(rows) - len(bottom))", "first = len(top)",
     "the Prism Module's on the first line"),
    ("the Prism Module's records right over the Card Skin Packs'",
     "views.gacha_history:_paired",
     "right = dict(enumerate(top))",
     "right = {first - len(top) + n: part for n, part in enumerate(top)}",
     "the Prism Module's on the first line"),
    ("the sheet's room kept for one tie",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._reserve",
     "for name in names:", "for name in names[:1]:",
     "the room of"),
    ("the first column's ties held to the second column's width",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._fit_ties",
     "limit = max(held, available - right_width - px(BESIDE_GAP))",
     "limit = available - right_width - px(BESIDE_GAP)",
     "at least"),
    ("the sheet left at the Banners list's old width",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._share_excess",
     "self._fill_overall()", "pass",
     "laid out to the list's new width"),
    ("the second column's ties cut to the room",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._fit_ties",
     "return Paired(rebuilt(row.left, full), row.right)",
     "return Paired(rebuilt(row.left, full), cut(row.right, 1))",
     "never cut"),
    ("the first column's ties run on under the second",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._fit_ties",
     "limit = max(held, available - right_width - px(BESIDE_GAP))",
     "limit = available",
     "under the second column"),
    ("the sheet's holder as wide as what it holds",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._write_sheet",
     "holder.configure(width=min(widest, room), height=height or 1)",
     "holder.configure(width=widest, height=height or 1)",
     "past the Banners list's"),
    ("the Pulls list's columns at the Banners list's gap",
     "ui.tabs.gacha_history_tab:GachaHistoryTab.setup_ui",
     "height=20, gap=PULLS_COLUMN_GAP)", "height=20)",
     "the Pulls list's columns"),
    ("the Offensive's and the Sortie's lists right under the Great Rift's",
     "ui.tabs.gacha_history_tab:GachaHistoryTab.setup_ui",
     ["body.grid_rowconfigure(2, weight=1)",
      'self.pair.grid(row=3, column=0, sticky="sw")'],
     ["body.grid_rowconfigure(3, weight=1)",
      'self.pair.grid(row=3, column=0, sticky="nw")'],
     "they sit at the foot"),
    ("the pulls list kept whole over a pair across the window",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._place_pair",
     "rowspan=3 if wide else 4,", "rowspan=4,",
     "the pair takes the room under it"),
    ("the pair kept under the banners however many seasons",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._size_standings",
     "and self._pair_width(natural) > width)", "and False)",
     "the window's whole width"),
    ("the pair's room shared by width rather than by season",
     "ui.tabs.gacha_history_tab:GachaHistoryTab._share",
     "return [min(n, int(k * s)) for n, s in zip(natural, per, strict=True)]",
     "return [min(n, int(k * 50)) for n in natural]",
     "each shows as many as the other"),
    ("an Expiring Items tip reaching back across the column gap",
     "ui.tabs.checklist_tab:ChecklistTab._fill_expiring",
     "text.insert(tk.END, COLUMN_SEP, (\"row\",))",
     "text.insert(tk.END, COLUMN_SEP, (\"row\",) + (() if field else "
     "self._expiring_tip(key, words)))",
     "not on its name"),
    ("an Expiring Items tip on the whole line",
     "ui.tabs.checklist_tab:ChecklistTab._fill_expiring",
     "tip = () if field else self._expiring_tip(key, words)",
     "tip = self._expiring_tip(key, segments[0][0])",
     "not on its name"),
    ("an Expiring Items tip saying the name, not what it does",
     "ui.tabs.checklist_tab:ChecklistTab._expiring_tip",
     "self._tips.bind_tag(self._expiring_text, tag, words)",
     "self._tips.bind_tag(self._expiring_text, tag, name)",
     "the pointer on"),
    ("Expiring Items tips bound again at each rewrite",
     "ui.tabs.checklist_tab:ChecklistTab._expiring_tip",
     "if tag not in self._expiring_tips:", "if True:",
     "hover handlers after a"),
    ("Expiring Items fitted to the whole tab, columns ignored",
     "ui.tabs.checklist_tab:ChecklistTab._expiring_fit",
     "room = (height - tallest - self._expiring_head.winfo_reqheight()",
     "room = (height - self._expiring_head.winfo_reqheight()",
     "more than the room down to the foot"),
    ("Expiring Items hung from the window's foot",
     "ui.tabs.checklist_tab:ChecklistTab.setup_ui",
     "block.pack(anchor=tk.W, padx=px((COLUMNS_PADX, 0)),",
     "block.pack(side=tk.BOTTOM, anchor=tk.W, padx=px((COLUMNS_PADX, 0)),",
     "not hang from the window's foot"),
    ("Expiring Items' block a line short of its lines",
     "ui.tabs.checklist_tab:ChecklistTab._fill_expiring",
     "height=len(lines) * pitch)", "height=(len(lines) - 1) * pitch)",
     "clipped without a word"),
    ("a finished page keeping its column",
     "ui.tabs.disaster_tab:DisasterTab._lay_out",
     "                self._columns[page][0].grid_remove()",
     "                pass", "kept its column"),
    ("a waiting reward on a finished page not blinking",
     "ui.tabs.disaster_tab:DisasterTab._draw",
     "                self._blinking.extend((done, total))",
     "                pass", "does not blink its count"),
    ("the gap padded inside the uniform cells",
     "ui.tabs.disaster_tab:DisasterTab._lay_out",
     'widget.grid(row=0, column=2 * at, sticky="nsew")',
     'widget.grid(row=0, column=2 * at, sticky="nsew",\n'
     '                            padx=px((COLUMN_GAP if at else 0, 0)))',
     "padded inside its cell"),
    ("the count in one label", "views.disaster:finished_count",
     'return "%d" % page.done, "/%d" % page.total',
     'return "%d/%d" % (page.done, page.total), ""',
     "a finished page's count reads"),
    ("a list's tip not bound", "views.disaster:row_tags",
     "        tags.append(tip_tag(row))", "        pass",
     "carry no tip"),
    ("the Units rows not read on a refresh",
     "ui.tabs.inventory_tab:InventoryTab.refresh_inventory",
     "        self._refresh_units()\n", "", "does not read the Units rows"),
    ("a shortfall drawn green",
     "views.inventory:units_lines",
     '"red" if read.spare < 0 else "green"',
     '"green"', "a shortfall reads"),
    ("the runs left out of a shortfall",
     "views.inventory:units_lines",
     'else UNITS_SHORT_WORDS if read.runs is None',
     'else UNITS_SHORT_WORDS if True', "a shortfall's words read"),
    ("a figure left-aligned",
     "ui.tabs.inventory_tab:InventoryTab._build_units_rows",
     "self.units_spare_label.grid(row=1, column=0, sticky=tk.E)",
     "self.units_spare_label.grid(row=1, column=0, sticky=tk.W)",
     "not right-aligned"),
    ("Core of Memory in the wrong colour",
     "ui.tabs.inventory_tab:InventoryTab._build_units_rows",
     "foreground=RARITY_COLORS[UNITS_CORE_RARITY]",
     "foreground=RARITY_COLORS[4]", "the Rare rarity's blue"),
    ("an Equipment name not marked",
     "ui.tabs.disaster_tab:DisasterTab._fill_page",
     "                self._tag_words(text, EQUIPMENT_TAG, name, start)",
     "                pass", "an Equipment name is not marked red"),
    ("a combatant name not marked",
     "ui.tabs.disaster_tab:DisasterTab._fill_page",
     "                self._tag_words(text, COMBATANT_TAG, name, start)",
     "                pass", "a combatant name is not marked purple"),
    ("a name marked inside a longer word",
     "ui.tabs.disaster_tab:DisasterTab._tag_words",
     'pattern = r"\\y%s\\y" % re.escape(words)',
     'pattern = re.escape(words)', "inside a longer word"),
    ("orange over a lit row's combatant name",
     "ui.tabs.disaster_tab:DisasterTab._build_page",
     "for tag, colour in ((LIT_TAG, LIT_COLOUR),\n"
     "                            (EQUIPMENT_TAG, EQUIPMENT_COLOUR),\n"
     "                            (COMBATANT_TAG, COMBATANT_COLOUR),",
     "for tag, colour in ((COMBATANT_TAG, COMBATANT_COLOUR),\n"
     "                            (LIT_TAG, LIT_COLOUR),\n"
     "                            (EQUIPMENT_TAG, EQUIPMENT_COLOUR),",
     "covers its combatant's name"),
    ("a button's line taking a requirement's pitch",
     "views.disaster:option_runs",
     "else OPTION_TAG,))]",
     "else OPTION_TAG, ROW_TAG))]",
     "takes a requirement's pitch"),
    ("a button on another variant left green",
     "views.disaster:option_runs",
     "(AWAY_TAG if option.here is False", "(AWAY_TAG if False",
     "not grey"),
    ("a button's variant not named",
     "views.disaster:option_runs",
     "    if option.variant:", "    if False:",
     "names its variant"),
    ("a lit row not lit", "views.disaster:row_tags",
     "        tags.append(LIT_TAG)", "        pass",
     "on its Event is not lit"),
    ("orange over a lit row's Equipment name",
     "ui.tabs.disaster_tab:DisasterTab._build_page",
     "for tag, colour in ((LIT_TAG, LIT_COLOUR),\n"
     "                            (EQUIPMENT_TAG, EQUIPMENT_COLOUR),",
     "for tag, colour in ((EQUIPMENT_TAG, EQUIPMENT_COLOUR),\n"
     "                            (LIT_TAG, LIT_COLOUR),",
     "covers its Equipment name"),
    ("a row just lit left below the foot",
     "ui.tabs.disaster_tab:DisasterTab._fill_page",
     "            text.see(newly_lit)", "            pass",
     "a row just lit scrolled to"),
    ("every rewrite scrolling to the lit row",
     "ui.tabs.disaster_tab:DisasterTab._fill_page",
     "if row.lit and row.id not in was_lit and newly_lit is None:",
     "if row.lit and newly_lit is None:", "scrolled again"),
    ("the finished column shown with nothing finished",
     "ui.tabs.disaster_tab:DisasterTab._lay_out",
     "            self._finished_frame.grid_remove()", "            pass",
     "shows with no page finished"),
    ("a new breakdown not selected", "ui.tabs.epione_tab:EpioneTab.refresh_epione",
     "        if newly:\n            self._select(newly[0])\n        elif",
     "        if False:\n            pass\n        elif",
     "newly broken down was not"),
    ("a second left opener kept beside the first",
     "views.epione:mark",
     "        offered[option.side] = option.number",
     "        offered[option.number] = option.side",
     "after marking openers 1 and 3"),
    ("the marks outliving a counseling",
     "views.epione:offered_pair",
     "if not offered or marked_at != person.done:",
     "if not offered:", "left them marked"),
    ("the lists inset where they meet", "ui.tabs.epione_tab:LIST_SIDES",
     "((LIST_INSET, 0), (0, 0), (0, LIST_INSET))",
     "((LIST_INSET, 0), (0, LIST_INSET), (LIST_INSET, LIST_INSET))",
     "the three lists' paddings"),
    ("the gauge's columns off by a run", "epione:runs_left",
     "return max(1, math.ceil((GAUGE_FULL - gauge) / average))",
     "return max(1, (GAUGE_FULL - gauge) // average)",
     "the Stress left and Apx. runs columns"),
    ("the columns fitted to their headings alone",
     "ui.tabs.epione_tab:EpioneTab._fit_columns",
     "+ [body.measure(v) for v in values])", ")",
     "wide where its widest text is"),
    ("the columns fitted without their space",
     "ui.tabs.epione_tab:EpioneTab._fit_columns",
     "width = widest + px(COLUMN_SPACE)", "width = widest",
     "wide where its widest text is"),
    ("the tip's words lost", "views.epione:RUNS_TIP",
     "Nightmare Mode makes no difference", "Nightmare Mode matters",
     "tip lost its words"),
    ("the counts left unaligned", "ui.tabs.epione_tab:EpioneTab._align_counts",
     "minsize=widest + inset)", "minsize=0)", "titles' columns are held"),
    ("a cure without its tier's colour", "views.epione:card_lines",
     "(state, CURE_TAG, TIER_TAG % min(band, len(TIER_COLOURS) - 1))",
     "(state, CURE_TAG)",
     "does not carry tier"),
    ("the advice on the other card", "views.epione:card_lines",
     "advised = offered and advice.opener == number",
     "advised = offered and advice.opener != number",
     "opener 3 keeps both sides"),
    ("the Highest GS preset never recorded",
     "views.inventory:rank_presets",
     "            best_gs_name = pname\n", "",
     "a fragment's Potential and Highest"),
    ("the Highest GS preset left out where it differs",
     "views.inventory:highest_potential_cell",
     'cell += f", GS [{gs_name}]"', "pass",
     "a fragment's row shows"),
    ("a maxed fragment's Highest GS preset left out",
     "views.inventory:highest_potential_cell",
     'return f"- [{gs_name}]" if gs_name else "-"', 'return "-"',
     "a fragment's row shows"),
]
