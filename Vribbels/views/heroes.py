"""What the tab shows, without a toolkit.
"""

import excursions
import game_client
import sortie_progress
from game_data.characters import CHARACTERS
from game_data import (
    ATTRIBUTE_COLORS,
    EQUIPMENT_SLOTS,
    PARTNER_EXP_TABLE,
    POTENTIAL_MAX_TOTAL,
    RARITY_STARTING_SUBSTATS,
    STATS,
    get_character_by_name,
    get_partner,
    get_partner_passive_info,
    get_partner_stats,
    set_bonus,
    get_potential_stat,
    get_potential_stat_bonus,
    get_potential_node_does,
    POTENTIAL_NODES,
)
from game_data.constants import DISPLAY_NAMES, FRIENDSHIP_BONUSES
from game_data.potential_7 import node_words
from game_data.sets import named_sets, set_pieces
from game_data.sets import set_name as set_name_of
from models.memory_fragment import compute_gs_bounds, normalize_gs


# UI label shown when a character has no preset assigned (default 1.0 weights).
DEFAULT_PRESET_LABEL = "Default Preset (all weights are 1.0)"



# Build-stat rows under the Character card: (left column key, right
# column key). None leaves that half of the row empty -- Element has no
# left-hand partner. Laid out on the Text widget's tab stops rather than
# by padding the text, so the two value columns align in a proportional
# font.
HERO_STAT_ROWS = [
    ("ATK", "CRate"),
    ("DEF", "CDmg"),
    ("HP", "Extra DMG%"),
    ("Ego", "DoT%"),
    (None, "Element"),
]

# Stat key -> the label shown for it. "Element" isn't a calculate_build_stats
# key; it's the summed matching-element DMG% mains, computed in
# show_hero_details.
HERO_STAT_DISPLAY = {
    "ATK": "ATK", "DEF": "DEF", "HP": "HP", "Ego": "Ego",
    "CRate": "Crit%", "CDmg": "CDMG", "Extra DMG%": "Extra%",
    "DoT%": "DoT%", "Element": "Element",
}

# Substat rows a gear cell always reserves. Four is the maximum any
# rarity reaches, so a cell is the same shape at every level and the
# set line below always lands in the same place.
GEAR_SUBSTAT_ROWS = 4

# The tag the node block's tab stops live on, and what marks the lines
# that take it.
CHAR_NODE_TAG = "nodes"

# The nodes whose effect is the combatant's own (node 7, node 5.1), by
# wire number: their short description carries the game's own words
# for the node as a tooltip (`potential_7.node_words`), on a tag of its
# own per node. Not the level beside it: a `Y` says nothing to explain.
CHAR_NODE_WORDS = tuple(game_client.OWN_TEXT_NODES.values())


def _node_words_tag(wire):
    return f"node_words_{wire}"

# Lines the Character panel always reserves under each heading, filled
# with blanks when there is less to say, so its height is the same for
# every combatant.
#
# Six slots hold at most three 2-piece sets, or two sets plus a Flex
# token -- three lines either way.
CHAR_SETS_LINES = 3
# One per node of the potential tree, so the block's height does not
# move between combatants. `POTENTIAL_NODES` is the list; padding to
# its length rather than stating a number keeps the two together.
CHAR_POTENTIAL_LINES = len(POTENTIAL_NODES)

# What a node that only unlocks reads, taken and untaken. Letters, not
# a tick and a cross: the glyphs are not in every face this app draws
# in, and a check holds the panels to ASCII for that reason.
CHAR_NODE_TAKEN = "Y"
CHAR_NODE_UNTAKEN = "-"
# Indents every line under a heading, so the card's four blocks read as
# the same kind of list.
CHAR_SUBLIST_INDENT = "  "

# The card's headings, in the order the blocks come.
CHAR_STATS_HEADING = "Stats:"
CHAR_BONUS_HEADING = "Affinity Bonus:"
CHAR_SETS_HEADING = "Sets:"
CHAR_POTENTIAL_HEADING = "Potential:"
# The tag on every heading after the first, which carries the gap
# between blocks (`rule_card_text`).
CHAR_BLOCK_TAG = "block"
# What the Affinity Bonus and Potential blocks read for a combatant the
# capture has nothing on -- one the user does not own.
CHAR_NO_DATA = "No character data available"


def _bonus_line(atk, def_, hp):
    """The Affinity Bonus block's one line."""
    return f"{CHAR_SUBLIST_INDENT}ATK +{atk}  DEF +{def_}  HP +{hp}"


def widest_node_wording(measure):
    """(text, px) for the widest third column any node line can show:
    what the node does, from the game data, for every combatant."""
    wordings = set()
    for res_id, data in CHARACTERS.items():
        if not isinstance(data, dict):
            continue
        for node in POTENTIAL_NODES:
            if not node.stat:
                wordings.add(get_potential_node_does(res_id, node))
                continue
            for level in range(node.max_level + 1):
                stat, bonus = get_potential_stat_bonus(
                    res_id, node.wire, level)
                if stat is None:
                    stat, bonus = get_potential_stat(res_id, node.wire), None
                if stat is None:
                    continue
                what = DISPLAY_NAMES.get(stat, stat)
                wordings.add(f"{what} +{bonus:g}%" if bonus else what)
    wordings.discard(None)
    wordings.discard("")
    if not wordings:
        return "", 0
    best = max(wordings, key=measure)
    return best, measure(best)


def char_card_plain_lines():
    """Every line the card can render that carries no tab stop: the
    headings, each Affinity level's bonus, every set name, and the
    placeholders."""
    lines = {CHAR_STATS_HEADING, CHAR_BONUS_HEADING, CHAR_SETS_HEADING,
             CHAR_POTENTIAL_HEADING, CHAR_SUBLIST_INDENT + CHAR_NO_DATA,
             CHAR_SUBLIST_INDENT + "-", CHAR_SUBLIST_INDENT + "None",
             f"{CHAR_SUBLIST_INDENT}{len(EQUIPMENT_SLOTS)} Flex"}
    lines.update(_bonus_line(atk, def_, hp)
                 for _level, atk, def_, hp in FRIENDSHIP_BONUSES)
    lines.update(CHAR_SUBLIST_INDENT + set_name_of(set_id)
                 for set_id in named_sets())
    return lines

# Treeview column ids, and the heading each shows. The id IS the sort
# key, so a heading click needs no lookup table.
HERO_COL_IDS = ("name", "grade", "attribute", "class", "level", "nodes",
                "ego", "affinity", "gs", "partner", "partner_level",
                "preset", "excursion", "sortie")
HERO_COL_TITLES = ("Combatant", "★", "Attribute", "Class", "LVL",
                   "Nodes", "Ego", "Affinity", "GS", "Partner", "LVL",
                   "Preset", "Excursion", "Sortie")

# What the Excursion column reads where the capture has not carried the
# excursion board. NOT `0/7`, which is what a combatant who has been on
# no excursion reads.
HERO_EXCURSION_NO_DATA = "-"

# Tag for a row whose Element the program does not know, so it still gets
# an explicit foreground rather than inheriting the theme's.
HERO_TAG_UNKNOWN = "_unknown_element"

# Prefix for the dimmed variant of an Element's row colour, worn by a
# combatant the user has not obtained. A Treeview tag colours a whole
# ROW and a row cannot carry two, so a missing row cannot be grey with
# a coloured Element cell -- it is one colour, and this makes that
# colour say both things at once.
HERO_TAG_MISSING = "_missing:"

# How far a missing row's colour is pulled toward the dim foreground.
# Far enough that a full roster reads as two groups at a glance, near
# enough that the Element is still the thing the colour says.
HERO_MISSING_FADE = 0.62

# Where the `Show missing characters` checkbox keeps its state.
HERO_SHOW_MISSING_KEY = "combatants_show_missing"


def _padded_sublist(tokens):
    """Indented lines, one per token, padded to CHAR_SETS_LINES.

    Every path through the Sets block comes here, the empty one included
    -- an early `return "None"` skipped both the indent and the padding,
    so an ungeared combatant's panel was a different shape from everyone
    else's.
    """
    lines = [CHAR_SUBLIST_INDENT + t for t in tokens[:CHAR_SETS_LINES]]
    lines += [""] * (CHAR_SETS_LINES - len(lines))
    return "\n".join(lines)




def compute_fragment_gs(
    fragment, weights: dict, bounds: tuple[float, float] | None = None
) -> float:
    """Pure function: gear score for one fragment using the given stat
    weights, normalized to a 0-100 scale via the preset's theoretical bounds.

    Substats only -- main stats are intentionally excluded (matches the
    formulas in memory_fragment.py and scoring_tab.py). However, the
    fragment's main stat type DOES affect normalization: bounds passed in
    (or computed lazily here) exclude that stat from the substat pool, so
    100 is reachable for any fragment given perfect substats relative to
    its main-stat constraint (Philosophy B).

    Args:
        weights: stat_name -> weight (missing keys default to 1.0).
        bounds:  pre-computed (min_raw, max_raw) for these weights with the
                 fragment's main stat excluded. Pass it in when scoring
                 many fragments under the same preset -- cache by main_stat
                 name to share across fragments with the same main.
                 Computed lazily otherwise.
    """
    raw = 0.0
    for sub in fragment.substats:
        stat_info = STATS.get(
            sub.raw_name, (sub.name, sub.name, sub.is_percentage, 1.0, 0.5)
        )
        max_roll = stat_info[3]
        if max_roll <= 0:
            continue
        normalized = sub.value / (max_roll * sub.roll_count)
        weight = weights.get(sub.name, 1.0)
        raw += normalized * sub.roll_count * weight
    raw *= 10

    if bounds is None:
        main_name = fragment.main_stat.name if fragment.main_stat else None
        bounds = compute_gs_bounds(weights, exclude_stat=main_name)
    return normalize_gs(raw, bounds)


def _fade(colour: str, toward: str, amount: float) -> str:
    """`colour` mixed `amount` of the way toward `toward`.

    Mixing rather than dimming: a plain darken pushes every Element
    toward black and they stop telling each other apart at the bottom.
    Toward the dim foreground they keep their hue and lose their
    insistence, which is what a row for something the user does not own
    should do.
    """
    def parts(value):
        value = value.lstrip("#")
        return [int(value[i:i + 2], 16) for i in (0, 2, 4)]

    a, b = parts(colour), parts(toward)
    return "#" + "".join(
        f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b, strict=True))


NO_USER = "No user data available"
PRESET_ASSIGN = "Assign preset to %s for custom Gear Score:"


def display_signature(optimizer):
    """A cheap hashable summary of everything the tab renders.

    Compared across a snapshot reload to decide whether a rebuild is
    worth its cost: most live capture events (upgrading, forging or
    dismantling a fragment that nobody has equipped) change nothing
    here, and the rebuild is expensive -- it destroys and recreates
    every row's labels and re-measures the detail pane's fixed sizes.

    Covers the user line, every field of CharacterInfo the rows or the
    detail pane read, and the identity + level of each EQUIPPED
    fragment (a level is the only thing that changes a fragment's
    substats, and hence its Gear Score). Sorted, so a reordered
    `characters` payload doesn't read as a change.

    Anything not covered here goes stale silently, so callers treat a
    raised exception as "changed" and rebuild.
    """
    u = optimizer.user_info
    chars = sorted(
        (
            name, ci.res_id, ci.level, ci.max_level, ci.limit_break,
            ci.exp, ci.friendship_index,
            # Every node, not the two stat ones: the list's Nodes
            # column and the panel's ten lines both read the whole
            # tree, and a node taken during a live capture has to
            # move them.
            tuple(sorted(ci.potential_nodes.items())),
            ci.partner_id, ci.partner_res_id, ci.partner_name,
            ci.partner_level, ci.partner_max_level,
            ci.partner_limit_break,
        )
        for name, ci in optimizer.character_info.items()
    )
    gear = sorted(
        (f.equipped_to, getattr(f, "id", 0) or 0, f.slot_num, f.level)
        for f in optimizer.fragments if f.equipped_to
    )
    # The Excursion column reads the excursion board, which is not
    # in CharacterInfo and so is not in `chars` above. Left out, an
    # excursion taken during a live capture would leave the count
    # showing its old value with nothing to say it had moved.
    board = tuple(sorted(excursions.counts(optimizer.raw_data).items()))
    # Same for the Sortie column, which reads the two ladders off
    # the raw snapshot. Finishing a rung during a live capture has
    # to move it, and nothing else here would notice.
    ladders = tuple(sorted(
        sortie_progress.progress(
            getattr(optimizer, "raw_data", None)).items()))
    return (
        (u.nickname, u.level, u.login_total, u.login_continuous,
         u.login_highest_continuous),
        tuple(chars),
        tuple(gear),
        board,
        ladders,
    )


def excursion_cell(board, char_info):
    """(count, shown) for one combatant's Excursion cell, the count
    None where there is nothing to sort by.

    A snapshot the excursion board never reached reads `-`, where a
    combatant with no row on a board that DID arrive reads 0: the
    server sends the board whole, so an absent row is a count.

    The denominator is PER COMBATANT, the game client's count of
    that combatant's types: no snapshot states a maximum. See
    `excursions.total`.
    """
    if char_info is None or not board:
        return None, HERO_EXCURSION_NO_DATA
    count = board.get(char_info.res_id, 0)
    return count, f"{count}/{excursions.total(char_info.res_id)}"


def user_line(user):
    if not user.nickname:
        return NO_USER
    return (f"User: {user.nickname}  |  Level {user.level}  |  "
            f"Logins: {user.login_total}, Streak {user.login_continuous} "
            f"(Best: {user.login_highest_continuous})")


def weights_for(preset_manager, preset_name):
    """A preset name's weights. None => default (1.0 all).

    Returning an empty dict is fine: compute_fragment_gs uses
    ``weights.get(stat, 1.0)`` so missing keys collapse to 1.0.
    """
    if preset_name is None or preset_manager is None:
        return {}
    weights = preset_manager.get_preset(preset_name)
    return weights if weights is not None else {}


def assigned_preset(character_preset_manager, preset_manager, hero_name):
    """The preset name assigned to a character, or None where no
    manager is wired up, the file is corrupted, the character has no
    assignment, or the assigned preset has since been deleted."""
    cpm = character_preset_manager
    if cpm is None or cpm.is_corrupted():
        return None
    name = cpm.get_preset_for(hero_name)
    if name is None:
        return None
    # Defensive: assignment to a now-deleted preset -> treat as default.
    # (Normal flow has scoring_tab clear these on delete; this guards
    # against edge cases like external file edits.)
    if preset_manager is not None and preset_manager.has_preset(name):
        return name
    return None


def hero_gs(gear, weights):
    """One combatant's total Gear Score under `weights`.

    Each fragment's bounds exclude its own main stat (Philosophy B),
    so the bounds are cached by main_stat across this combatant's
    pieces rather than recomputed per fragment. The cache is
    deliberately per-CALL: sharing it across combatants, keyed by
    (preset_name, main_stat), was tried and reverted -- in current
    use every combatant has a unique preset, so a shared cache never
    hits and only adds overhead.
    """
    bounds_cache = {}
    gs = 0.0
    for f in gear:
        main_name = f.main_stat.name if f.main_stat else None
        if main_name not in bounds_cache:
            bounds_cache[main_name] = compute_gs_bounds(
                weights, exclude_stat=main_name)
        gs += compute_fragment_gs(f, weights, bounds_cache[main_name])
    return gs


def gs_cell(gs):
    return f"{gs:.0f}" if gs > 0 else "-"


def preset_cell(preset_name):
    return "-" if preset_name is None else preset_name


def roster(optimizer, show_missing):
    """(owned, listed): every combatant the capture knows about, and
    those plus, with `show_missing`, everyone in the game. In ADDITION
    to the owned, so a combatant captured but absent from CHARACTERS
    -- a release this build has no entry for -- is still listed.
    `optimizer.characters` holds only those wearing a fragment, which
    is the smallest of the sets and never the roster."""
    owned = set(optimizer.characters) | set(optimizer.character_info)
    listed = set(owned)
    if show_missing:
        listed |= {c["name"] for c in CHARACTERS.values()
                   if isinstance(c, dict) and c.get("name")}
    return owned, listed


def hero_row(hero, char_info, preset_name, gs, missing, board, sortie):
    """One combatant's row data: the numbers the sort reads and the
    words the cells show."""
    hero_data = get_character_by_name(hero)
    if char_info:
        level = char_info.level
        max_level = char_info.max_level
        nodes = sum(char_info.potential_nodes.values())
        ego = char_info.limit_break
        affinity = char_info.friendship_index
        res_id = char_info.res_id
        # Partner column: name + level. Unknown equipped partners
        # show "#res_id" (matching the detail card's fallback); no
        # partner -> "-".
        if char_info.partner_id:
            pname = char_info.partner_name
            if not pname or pname == "Unknown":
                pname = (f"#{char_info.partner_res_id}"
                         if char_info.partner_res_id else "?")
            partner_str = f"{pname} {char_info.partner_level}"
            partner_name_part = pname
            partner_level_part = str(char_info.partner_level)
        else:
            partner_str = partner_name_part = "-"
            partner_level_part = ""
    else:
        level = max_level = nodes = ego = affinity = res_id = 0
        partner_str = partner_name_part = "-"
        partner_level_part = ""
    excursion_done, excursion_str = excursion_cell(board, char_info)
    return {
        "name": hero,
        # Not in the capture at all: every number on the row is a
        # placeholder, and its colour says so.
        "missing": missing,
        "grade": hero_data.get("grade", 0),
        "attribute": hero_data.get("attribute", "Unknown"),
        "class": hero_data.get("class", "Unknown"),
        "level": level,
        "max_level": max_level,
        # Summed node levels. The NUMBER, not the `42/45` the cell
        # shows -- a sort on the string would order 9 after 42.
        "nodes": nodes,
        "ego": ego,
        "affinity": affinity,
        "gs": gs,
        "partner": partner_str,
        # Split parts for the two-label Partner cell (name left-
        # aligned, level right-aligned); "partner" above stays the
        # combined string for sorting.
        "partner_name_part": partner_name_part,
        "partner_level_part": partner_level_part,
        "preset": preset_cell(preset_name),
        # Excursion types done, the NUMBER for the sort, and the `7/7`
        # the cell shows.
        "excursion_done": excursion_done,
        "excursion": excursion_str,
        # How many Sortie rungs this combatant has finished, or None
        # where the capture has not carried the ladders. The NUMBER,
        # so the column sorts 10 after 3 rather than before it.
        "sortie_done": (sortie.get(res_id) or (None,))[0],
    }


SORT_KEYS = {
    "name": lambda h: h["name"],
    "grade": lambda h: h["grade"],
    "attribute": lambda h: h["attribute"],
    "class": lambda h: h["class"],
    "level": lambda h: h["level"],
    "nodes": lambda h: h["nodes"],
    "ego": lambda h: h["ego"],
    "affinity": lambda h: h["affinity"],
    "gs": lambda h: h["gs"],
    "partner": lambda h: h["partner_name_part"],
    "partner_level": lambda h: h["partner_level_part"],
    "preset": lambda h: h["preset"],
    # Unknown sorts as its own group rather than as zero, so a roster
    # the capture has no ladders (or board) for does not read as
    # everyone being equally behind.
    "excursion": lambda h: (h["excursion_done"] is not None,
                            h["excursion_done"] or 0),
    "sortie": lambda h: (h["sortie_done"] is not None,
                         h["sortie_done"] or 0),
}


def sort_rows(rows, column, reverse):
    """`rows` in place, by `column`."""
    rows.sort(key=SORT_KEYS.get(column, SORT_KEYS["name"]), reverse=reverse)


def first_reverse(column):
    """A column's first click: the numbers largest first."""
    return column in ["gs", "grade", "ego", "affinity", "partner_level",
                      "excursion", "sortie"]


def row_cells(h):
    """(values, tag) of one row. The row's Element tag is what colours
    it; an Element the program has no colour for falls back to the
    plain foreground rather than the theme's default."""
    owned = h["max_level"] > 0
    sortie_str = ("-" if h["sortie_done"] is None
                  else f"{h['sortie_done']}/{sortie_progress.TOTAL}")
    values = (h["name"], f"{h['grade']}*", h["attribute"], h["class"],
              str(h["level"]) if owned else "-",
              f"{h['nodes']}/{POTENTIAL_MAX_TOTAL}" if owned else "-",
              f"E{h['ego']}" if owned else "-",
              str(h["affinity"]) if owned else "-", gs_cell(h["gs"]),
              h["partner_name_part"], h["partner_level_part"],
              h["preset"], h["excursion"], sortie_str)
    tag = (h["attribute"] if h["attribute"] in ATTRIBUTE_COLORS
           else HERO_TAG_UNKNOWN)
    if h.get("missing"):
        tag = HERO_TAG_MISSING + tag
    return values, tag


def stat_values(stats, gear, attribute):
    """The stat block's figures, by stat key. Element% is the
    matching-element DMG% main(s) for this character's attribute (0 for
    Unknown-attribute characters, since the tab has no element
    override)."""
    elem_pct = 0.0
    if attribute and attribute != "Unknown":
        target = f"{attribute} DMG%"
        elem_pct = sum(p.main_stat.value for p in gear
                       if p.main_stat and p.main_stat.name == target)
    return {
        "ATK": f"{stats.get('ATK', 0):.0f}",
        "DEF": f"{stats.get('DEF', 0):.0f}",
        "HP": f"{stats.get('HP', 0):.0f}",
        "Ego": f"{stats.get('Ego', 0):.0f}",
        "CRate": f"{stats.get('CRate', 0):.1f}%",
        "CDmg": f"{stats.get('CDmg', 0):.1f}%",
        "Extra DMG%": f"{stats.get('Extra DMG%', 0):.1f}%",
        "DoT%": f"{stats.get('DoT%', 0):.1f}%",
        "Element": f"{elem_pct:.1f}%",
    }


def bonus_text(char_info):
    """The Affinity Bonus block's line, or a dash with no capture.

    The level itself is the list's Affinity column; this is what it
    grants.
    """
    if not char_info:
        return CHAR_SUBLIST_INDENT + "-"
    return _bonus_line(*char_info.friendship_bonus[:3])


def node_line(char_info, node):
    """One node's line in the Character panel.

    THREE COLUMNS, separated by tabs and ruled by the stops on
    `CHAR_NODE_TAG`: the node's name, its level or whether it is
    taken, and what it does. A node with nothing to say in the
    third column emits no tab for it, so the line ends at its
    level rather than at a stop.

    Which shape the middle column takes is a property of the NODE
    rather than of the combatant, so the block keeps its columns
    whoever is selected:

    * a node that only unlocks reads `Y` or `-`;
    * a STAT node reads its level, and its third column is what it
      raises -- per character, and known before the node is taken,
      so even an unlevelled one names its stat. `?` there means
      this build has no entry for the combatant at all;
    * every other node reads its level and what it improves.
    """
    level = char_info.potential_nodes.get(node.wire, 0)
    does = get_potential_node_does(char_info.res_id, node)
    if node.stat:
        stat, bonus = get_potential_stat_bonus(
            char_info.res_id, node.wire, level)
        if stat is None:
            stat = get_potential_stat(char_info.res_id, node.wire)
            bonus = None
        if stat is None:
            does = "?"
        else:
            does = DISPLAY_NAMES.get(stat, stat)
            if bonus:
                does = f"{does} +{bonus:g}%"
        shown = str(level)
    elif node.max_level == 1:
        # `Y` and `-`, not a tick and a cross: the panels this app
        # draws are read in fonts whose glyph coverage a check
        # enforces, and those two are not in all of them.
        shown = CHAR_NODE_TAKEN if level else CHAR_NODE_UNTAKEN
    else:
        shown = str(level)
    line = f"{CHAR_SUBLIST_INDENT}Node {node.shown}:\t{shown}"
    return f"{line}\t{does}" if does else line


def potential_text(char_info):
    """The Potential block: one line per node of the tree, in the
    same shape whether or not the node is levelled, so the block
    does not change height between combatants. `POTENTIAL_NODES` is
    the order. With no capture, the placeholder in the first line
    and the rest blank, still to the block's height."""
    if char_info:
        lines = [node_line(char_info, node) for node in POTENTIAL_NODES]
    else:
        lines = [CHAR_SUBLIST_INDENT + CHAR_NO_DATA]
    lines = lines[:CHAR_POTENTIAL_LINES]
    lines += [""] * (CHAR_POTENTIAL_LINES - len(lines))
    return "\n".join(lines)


def stats_text(values):
    """The two-column build-stat block for the Character card.

    Cells are separated by TAB characters and land on the tab stops
    the tab configures: value stops are right-aligned so the numbers
    line up despite the proportional font, name stops left-aligned. A
    row whose left key is None still emits both of the left pair's
    tabs, so the right-hand column stays on its own stops.

    `values` maps stat key -> already-formatted string; missing keys
    render as "-", which is what a combatant the snapshot does not
    hold shows. One wearing no fragments shows its stats without them.

    Each line opens on the indent every block under a heading has.
    The stops are measured from the Text's edge, not from the indent,
    so they carry it too.
    """
    lines = []
    for left_key, right_key in HERO_STAT_ROWS:
        if left_key is None:
            left = "\t"
        else:
            left = (f"{HERO_STAT_DISPLAY[left_key]}\t"
                    f"{values.get(left_key, '-')}")
        right = ""
        if right_key is not None:
            right = (f"{HERO_STAT_DISPLAY[right_key]}\t"
                     f"{values.get(right_key, '-')}")
        lines.append(f"{CHAR_SUBLIST_INDENT}{left}\t{right}")
    return "\n".join(lines)


def sets_text(gear):
    """The Sets lines for a character: the ACTIVE set names (those
    whose equipped count meets their piece requirement), WITHOUT piece
    counts, plus an "N Flex" token for leftover slots. Mirrors the
    Optimizer Results "Sets" logic, but for a set the program has no
    entry for: the card says what is worn, so that set counts by the
    game client's pieces and shows by its name, where the optimizer,
    with no model to weigh it by, takes it for flex.

    Shared by the card and the fixed-size computation so both measure
    the same string.
    """
    if not gear:
        return _padded_sublist(["None"])
    set_counts = {}
    for p in gear:
        set_counts[p.set_id] = set_counts.get(p.set_id, 0) + 1
    active_names = []
    flex = 0
    for sid, cnt in set_counts.items():
        pieces = set_pieces(sid)
        if pieces is None:
            flex += cnt
            continue
        if cnt >= pieces:
            active_names.append(set_name_of(sid))
            flex += cnt - pieces
        else:
            flex += cnt
    active_names.sort()
    parts = list(active_names)
    if flex > 0:
        parts.append(f"{flex} Flex")
    return _padded_sublist(parts)


def character_card(char_info, gear, values):
    """The full Character card text: the stat block, the Affinity
    bonus, the Sets and the Potential nodes, in that order.

    The combatant's level, grade, element, class, Ego Manifestation
    and Affinity level are the list's columns, and the card does not
    repeat them.
    """
    return (
        f"{CHAR_STATS_HEADING}\n{stats_text(values)}\n"
        f"{CHAR_BONUS_HEADING}\n{bonus_text(char_info)}\n"
        f"{CHAR_SETS_HEADING}\n{sets_text(gear)}\n"
        f"{CHAR_POTENTIAL_HEADING}\n{potential_text(char_info)}"
    )


def card_line_tags(card):
    """(line number, tag) for the card's lines that take one: the node
    lines their own tab stops, and the headings after the first the gap
    above them. Tagged by what they SAY rather than by line number: a
    block's position moves with anything added above it, and a stale
    number would rule the wrong lines without erroring."""
    prefix = f"{CHAR_SUBLIST_INDENT}Node "
    spaced = (CHAR_BONUS_HEADING, CHAR_SETS_HEADING, CHAR_POTENTIAL_HEADING)
    out = []
    for number, line in enumerate(card.split("\n"), start=1):
        if line.startswith(prefix):
            out.append((number, CHAR_NODE_TAG))
        elif line in spaced:
            out.append((number, CHAR_BLOCK_TAG))
    return out


def node_word_spans(card, res_id):
    """(tag, line number, column) where each node in `CHAR_NODE_WORDS`
    starts its description, past its second tab, to the line's end. A
    node the game client has no words for has none, since the tag's
    underline promises a tip, and so does a line with no
    description."""
    lines = card.split("\n")
    out = []
    for node in POTENTIAL_NODES:
        if node.wire not in CHAR_NODE_WORDS or not res_id \
                or not node_words(res_id, node.wire):
            continue
        prefix = f"{CHAR_SUBLIST_INDENT}Node {node.shown}:\t"
        for number, line in enumerate(lines, start=1):
            does = line.find("\t", len(prefix)) \
                if line.startswith(prefix) else -1
            if does >= 0:
                out.append((_node_words_tag(node.wire), number, does + 1))
    return out


def partner_text(char_info):
    """The Partner frame's text: a known partner's full card, an
    equipped-but-unknown res_id's id line, or a placeholder."""
    if char_info is None:
        return "No partner data"
    if char_info.partner_name:
        partner_stats = get_partner_stats(char_info.partner_res_id,
                                          char_info.partner_level)
        partner_data = get_partner(char_info.partner_res_id)
        partner_grade = partner_data.get("grade", 3)
        partner_class = partner_data.get("class", "Unknown")
        passive_info = get_partner_passive_info(
            char_info.partner_res_id, char_info.partner_limit_break)
        # Partner res_id not in PARTNERS: get_partner falls back to the
        # DEFAULT_PARTNER placeholder whose name is "Unknown" -- show
        # the res_id AS the name so the user can identify/report the
        # missing entry (partners.py's docstring expects exactly this
        # workflow).
        display_name = char_info.partner_name
        if display_name == "Unknown" or partner_data.get("name") == "Unknown":
            display_name = f"#{char_info.partner_res_id}"
        # The Exploration Passives, one a line, at the partner's own
        # limit break, under everything else.
        exploration = "".join(
            f"\n{name}: {text}"
            for name, text in passive_info["exploration"])
        # The level against the top any partner reaches, the exp
        # table's last row (the client's where it was read), not
        # against the cap the partner's promotion sets.
        top = PARTNER_EXP_TABLE[-1][1] if PARTNER_EXP_TABLE else 60
        head = "  |  ".join((
            display_name,
            f"{partner_grade:g}★ {partner_class}",
            f"LVL: {char_info.partner_level}/{top}",
            f"Ego: E{char_info.partner_limit_break}",
            f"Stats: ATK+{partner_stats['atk']}, "
            f"DEF+{partner_stats['def']}, HP+{partner_stats['hp']}"))
        return (
            f"{head}\n"
            f"\n{passive_info['passive_name']}  [Passive]\n"
            f"{passive_info['passive_desc']}\n"
            f"\n{passive_info['ego_name']} - {passive_info['ego_cost']} EP"
            f"  [Ego Skill]\n"
            f"{passive_info['ego_desc']}"
            + (f"\n\n[Exploration Passives]{exploration}"
               if exploration else "")
        )
    if char_info.partner_id:
        if char_info.partner_res_id:
            return (f"Unknown partner "
                    f"(res_id {char_info.partner_res_id}, "
                    f"instance {char_info.partner_id})")
        return f"Unknown partner (instance {char_info.partner_id})"
    return "No partner equipped"


def roll_parts(sub):
    """A substat's rolls as (text, kind) pairs, one per roll: kind
    "max", "min" or None."""
    stat_info = STATS.get(sub.raw_name, (sub.name, sub.name,
                                         sub.is_percentage, 1.0, 0.5))
    max_roll, min_roll = stat_info[3], stat_info[4]
    if sub.roll_count > 1 and sub.rolls:
        # Has upgrades - format: "Stat +total (base,+upg1,+upg2)"
        parts = []
        for roll in sub.rolls:
            if roll.stat_type in [1, 2]:  # Base or added stat
                val_str = (f"{roll.value:.0f}" if not sub.is_percentage
                           else f"{roll.value:.1f}")
                kind = ("max" if roll.is_max_roll
                        else "min" if roll.is_min_roll else None)
            else:  # Upgrade roll (type 3)
                val_str = (f"+{roll.value:.0f}" if not sub.is_percentage
                           else f"+{roll.value:.1f}")
                kind = ("max" if abs(roll.value - max_roll) < 0.01
                        else "min" if abs(roll.value - min_roll) < 0.01
                        else None)
            parts.append((val_str, kind))
        return parts
    # Single roll - just the total
    val_str = sub.format_value()
    if sub.rolls:
        if sub.rolls[0].is_max_roll:
            return [(val_str, "max")]
        if sub.rolls[0].is_min_roll:
            return [(val_str, "min")]
    return [(val_str, None)]


def roll_tag(kind, fallback):
    """The tag that paints a roll of this kind."""
    return {"max": "max_roll", "min": "min_roll"}.get(kind, fallback)


def gear_cell(slot_num, piece, gear, piece_gs, pot_gap, level_gap):
    """What one Equipped Memory Fragments cell says, one line each:

        main stat        GS: n  Potential: a-b        Slot  +level
        q%  substat +total (base | +upg, +upg)
        ... one per substat ...
        Set name (n) bonus description, wrapped

    As [(line tag, the newline's tags, [(text, tags)])]: the line tag
    (`toprow` / `subrow`, the columns' tab stops) covers the line's
    runs; the first line has no newline before it (None). `rarity` is
    the tag the slot name and the main stat take, coloured by the
    fragment's rarity. `pot_gap` goes between GS and Potential,
    `level_gap` between the slot's name and its level: the tab's spacing
    levers.
    """
    slot_name = EQUIPMENT_SLOTS.get(slot_num, f"Slot {slot_num}")
    if piece is None:
        return [("toprow", None, [("Empty", ("rarity",)), ("\t\t", ()),
                                  (slot_name, ("rarity",))])]
    top = []
    if piece.main_stat:
        top.append((f"{piece.main_stat.name}  "
                    f"+{piece.main_stat.format_value()}", ("rarity",)))
    top.append(("\t", ()))
    top.append((f"GS: {piece_gs:.0f}", ("gs",)))
    if piece.potential_low != piece.potential_high:
        top.append((f"{pot_gap}Potential: "
                    f"{piece.potential_low:.0f}-"
                    f"{piece.potential_high:.0f}", ("pot",)))
    top.append(("\t", ()))
    top.append((f"{slot_name}{level_gap}+{piece.level}", ("rarity",)))
    lines = [("toprow", None, top)]

    num_starting = RARITY_STARTING_SUBSTATS.get(piece.rarity_num, 3)
    for i, sub in enumerate(piece.substats[:4]):
        runs = [("\t", ()), (f"{sub.get_roll_quality_pct():.0f}",
                             ("quality",)), ("\t", ())]
        # An ADDED substat -- one the fragment gained on level-up
        # rather than starting with -- carries its own tag, the same
        # colour today and the hook if it ever stops being.
        base_tag = "added" if i >= num_starting else "default"
        parts = roll_parts(sub)
        if sub.roll_count > 1:
            runs.append((f"{sub.name} +{sub.format_value()} (", (base_tag,)))
            for idx, (text, kind) in enumerate(parts):
                if idx == 1:
                    runs.append((" | ", (base_tag,)))
                elif idx > 1:
                    runs.append((", ", (base_tag,)))
                runs.append((text, (roll_tag(kind, "normal"),)))
            runs.append((")", (base_tag,)))
        else:
            runs.append((f"{sub.name} +", (base_tag,)))
            value_tag = (roll_tag(parts[0][1], base_tag) if parts
                         else base_tag)
            runs.append((sub.format_value(), (value_tag,)))
        lines.append(("subrow", (), runs))

    # A fragment below max level carries fewer than four substats (a
    # level-0 Legendary three, a Rare two, an Uncommon one), and a
    # short block pulled the set line up with it -- so cells in the
    # same row disagreed about where anything sat. Reserve the missing
    # rows so every cell has the same shape whatever the fragment's
    # level.
    for _ in range(GEAR_SUBSTAT_ROWS - len(piece.substats[:4])):
        lines.append(("subrow", (), [("\t-\t-", ("placeholder",))]))

    # The set's name shows live when this combatant has the set's
    # required pieces equipped and dim otherwise, which is the
    # at-a-glance signal for whether the bonus is actually running.
    # One line however the wording breaks: the game's own words, for a
    # set with none of the maintainer's, can carry line breaks.
    words = " ".join(set_bonus(piece.set_id).split())
    required = set_pieces(piece.set_id) or 999
    equipped_in_set = sum(1 for p in gear if p.set_id == piece.set_id)
    set_tag = "set_live" if equipped_in_set >= required else "set_dim"
    lines.append((None, (set_tag,), [
        (f"{piece.set_name} ({piece.get_set_pieces()}) {words}",
         (set_tag,))]))
    return lines
