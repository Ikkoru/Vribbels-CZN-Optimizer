"""Inventory tab for viewing and filtering Memory Fragments.


Where to look when you want to change X
=======================================

  Filter checkboxes:     populate_main_stat_filters, populate_set_filters,
                         rarity / equipped / slot filter logic.
                         constants.SLOT_MAIN_STATS, which the game
                         client fills, says which main-stat checkboxes
                         a slot enables; MAIN_STAT_LAYOUT (below) fixes
                         where each one sits.
  ROW_TOP_PAD:           manual pixel spacing between checkbox-grid rows
                         to keep groups visually separated. Tied to the
                         MAIN_STAT_LAYOUT row layout; if you reorder
                         that, revisit these too.
  Highest GS column:     refresh_inventory iterates each preset once per
                         fragment to compute the max GS. Bounds are
                         precomputed per preset (via
                         _presets_for_highest_gs) and reused across all
                         fragments to keep the per-cell cost low.
  Highest Pot. column:   same pattern, plus tracks the matching (low,
                         high) pair so display can show a range. The
                         pair comes from the SAME preset that produced
                         the max high (not a synthetic mix).
  Active preset label:   refresh_active_preset_label -- reads the name
                         from the Scoring tab (which owns the applied-
                         weights state) and is called from
                         refresh_inventory, so it tracks every apply.
  Header tooltips:       _on_tree_motion arms the shared Tooltip off the
                         column under the pointer. A Treeview heading is
                         not a widget, so there is nothing to bind and
                         the delay is driven by hand.
  Sort direction:        first click on a column defaults to descending
                         except for the "Highest" columns which default
                         to ascending (the use case is finding bad MFs,
                         not best).
"""

import time
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
import fragment_costs
import game_client
import item_amounts
from game_data import EQUIPMENT_SLOTS, RARITY_COLORS, SETS, set_bonus
from game_data.sets import named_sets, set_named, set_pieces
# Aliased: `set_name` is what the set filter's loops call each name.
from game_data.sets import set_name as set_name_of
from game_data.characters import ATTRIBUTE_COLORS
# User-facing stat-name overrides (e.g. "Flat ATK" -> "ATK Flat",
# "CDmg" -> "CDMG%"). Applied when rendering the tree's Main / Sub
# columns so the Memory Fragments tab matches the Optimizer tab.
from game_data.constants import DISPLAY_NAMES, MAX_LEVEL, SLOT_MAIN_STATS
from models.memory_fragment import (cached_potential_band,
                                    compute_gs_bounds,
                                    compute_fragment_potential,
                                    compute_fragment_potential_band)
from ..base_tab import BaseTab
from ..utils.all_none_row import make_all_none_row
from ..utils.checkbox import make_checkbox
from ..utils.combobox_nav import bind_combobox_nav
from ..utils.label_width import column_px
from ..utils.tooltip import Tooltip
from .heroes_tab import compute_fragment_gs
from upgrade_log_filters import (
    filter_flags, presets_for_fragment, selected_log_presets,
)
from ui.scaling import px, px_after, px_spans


# Where the Upgrade Log Settings checkbox's state is kept. Its own
# key rather than one of the `upgrade_log_*` four: those say what
# the FILTERS do, and this says who reads them.
INV_USE_LOG_FILTERS_KEY = "inventory_use_upgrade_log_filters"


# The narrowest the Sets panel's contents may be, borders included, at
# 100%; it takes `px` like any stated distance. A floor, not a width:
# filled, the panel's contents run past it at both scales, so it binds
# only once the counts empty out.
#
# What it prevents is the panel collapsing: its columns are fitted to
# the counts they show, so anything that empties them makes it narrow.
# Reserving room for the widest count a column could hold instead would
# make the panel wider than its contents need at 100%.
SETS_PANEL_MIN_W = 741

# How far the active-preset caption's own inset is pulled back, so its
# INK lands where the rule measures to rather than the widget's edge.
# See the call site. The Level caption takes the same trim on its RIGHT,
# where its ink has to end level with the Slots panel's border.
PRESET_LABEL_TRIM = -3

# The rows under Main Stats: their distance below the panel, and what
# each of a sentence's two labels gives back of a label's inset where
# they meet.
UNITS_ROWS_DROP = 5
UNITS_WORDS_JOIN = 2
# The words after each figure. The first sentence's end is its own
# label, in the colour of the `Rare` rarity.
UNITS_NEEDED_WORDS = "Units needed to level all to Lv3 + use up all "
UNITS_CORE_WORDS = "Core of Memory"
UNITS_CORE_RARITY = 3
UNITS_SPARE_WORDS = "Units to spare"
UNITS_SHORT_WORDS = "Units needed."
UNITS_RUNS_WORDS = ("Units needed. Equal to %s x6 runs of "
                    "Growth - Unit - Difficulty 6.")

# The Level filter: one level, or every level. The levels run from 0 to
# the highest any rarity reaches, so a rarity capped lower simply has no
# fragments at the top ones.
LEVEL_ALL = "All"
LEVEL_CHOICES = [LEVEL_ALL] + [str(n) for n in range(MAX_LEVEL + 1)]

# The least the active-preset caption keeps between its wrapped words
# and the Level filter beside it: two unrelated controls side by side.
# A floor, because a wrap moves whole words: a reading above it is the
# next word not fitting. See `_fit_preset_wrap`.
# spacing: minimum -- control group ↔ control group -- label, dropdown ↔
PRESET_TO_LEVEL_GAP = 16

# How long a refresh works out middle-80% bands itself, and how long
# each slice of the rest takes between UI events. A band is a
# millisecond or so; every fragment's under every preset, the first
# time, is a second or more.
BAND_BUDGET_S = 0.1
BAND_SLICE_S = 0.015

# `best_potential`'s answer while a band it needs is not worked out, and
# what the Potential columns show for it meanwhile.
PENDING = object()
PENDING_CELL = "…"


def best_potential(fragment, ranked, likely,
                   band=compute_fragment_potential_band):
    """(low, high, preset name) for the preset whose Potential reaches
    highest, or None for no presets. `ranked` holds (ceiling, floor,
    preset index, name, weights, bounds) per preset, in list order.

    With `likely`, highest by the middle 80%'s top, found without
    working out every preset's band, which is the slow part: a band's
    top never passes its ceiling, so presets are tried ceiling first and
    the search stops at the first whose ceiling cannot beat the best top
    so far. A tie goes to the higher ceiling, then to the preset listed
    first -- without `likely`, straight to the one listed first.

    `band(fragment, weights, bounds)` gives a band, or None for one not
    worked out yet, which makes the answer PENDING.
    """
    best = None
    if not likely:
        for high, low, _index, name, _weights, _bounds in ranked:
            if best is None or high > best[1]:
                best = (low, high, name)
        return best
    for high, _low, _index, name, weights, bounds in sorted(
            ranked, key=lambda entry: (-entry[0], entry[2])):
        if best is not None and high <= best[1]:
            break
        got = band(fragment, weights, bounds)
        if got is None:
            return PENDING
        low, top = got
        if best is None or top > best[1]:
            best = (low, top, name)
    return best


def highest_potential_cell(low, high, potential_name, gs_name):
    """The Highest Potential cell: the range and the preset it came from,
    then the preset behind the Highest GS column's value where that is a
    different one.

    A fully leveled fragment has no range, so the cell is a dash and the
    Highest GS preset: the Highest GS column already shows the value.
    """
    if low == high:
        return f"- [{gs_name}]" if gs_name else "-"
    cell = f"{low:.0f}-{high:.0f}"
    if potential_name:
        cell += f" [{potential_name}]"
    if gs_name and gs_name != potential_name:
        cell += f", GS [{gs_name}]"
    return cell


def _stat_order(stat):
    """A stat cell's sort key: grouped by the stat's name as the cell
    shows it, the highest value first within one, and no stat last."""
    if stat is None:
        return (1, "", 0.0)
    return (0, DISPLAY_NAMES.get(stat.name, stat.name), -stat.value)


def _sub_order(index):
    return lambda f: _stat_order(
        f.substats[index] if index < len(f.substats) else None)


# Each column's sort key, by the id its heading hands `sort_inventory`.
# A column missing here sorts by GS, with nothing on screen to say so --
# `check_tabs_build` holds every column of the list to a key.
SORT_KEYS = {
    "slot": lambda f: f.slot_num,
    "set": lambda f: f.set_name,
    "main": lambda f: _stat_order(f.main_stat),
    "lvl": lambda f: f.level,
    "sub1": _sub_order(0),
    "sub2": _sub_order(1),
    "sub3": _sub_order(2),
    "sub4": _sub_order(3),
    "gs": lambda f: f.gear_score,
    "potential": lambda f: f.shown_potential[1],
    "equipped": lambda f: f.equipped_to or "",
    "highest_gs": lambda f: f.highest_preset_gs,
    # By the top, as the Potential column sorts. At max level the top is
    # the GS under the same preset, so this falls back to Highest GS.
    "highest_potential": lambda f: f.highest_preset_potential_high,
}


MAIN_STAT_DISPLAY = [
    ("ATK%",      "ATK%"),
    ("DEF%",      "DEF%"),
    ("HP%",       "HP%"),
    ("Crit%",     "CRate"),
    ("CritDMG%",  "CDmg"),
    ("Passion%",  "Passion DMG%"),
    ("Justice%",  "Justice DMG%"),
    ("Order%",    "Order DMG%"),
    ("Void%",     "Void DMG%"),
    ("Instinct%", "Instinct DMG%"),
    ("Ego",       "Ego"),
]

# Layout grid for the Main Stats filter — fixed positions so checkboxes never
# jump around when slot selections change. Format: list of rows, each row is
# a list of display labels.
MAIN_STAT_LAYOUT = [
    ["ATK%", "DEF%", "HP%", "Ego"],
    ["Crit%", "CritDMG%"],
    ["Passion%", "Justice%", "Order%"],
    ["Void%", "Instinct%"],
]


class InventoryTab(BaseTab):
    """
    Inventory tab displays all Memory Fragments with filtering options.

    Provides filters by slot, set, main stat, rarity, and equipped status.
    Updates automatically when data is loaded via populate_set_filters().
    """

    def __init__(self, parent, context):
        super().__init__(parent, context)

        # Filter state
        self.inv_slot_vars = {}
        self.inv_set_vars = {}
        # Main stats: keyed by display label (e.g. "Crit%"), value is BooleanVar.
        # Always-on by default, switched off only by None button or slot toggle.
        self.inv_main_stat_vars = {}
        # Mirror the checkbox widgets so we can disable/enable them dynamically.
        self.inv_main_stat_checks = {}
        # Display label -> canonical name (filled at startup).
        self.inv_main_stat_canonical = dict(MAIN_STAT_DISPLAY)

        # Unknown main stats discovered in the loaded data (canonical name == raw).
        # Keyed by canonical name, displayed in their own row at the bottom.
        self.inv_unknown_main_stat_vars = {}
        self.inv_unknown_main_stat_checks = {}

        self.inv_unequipped_var = None
        # The Level filter's choice: `LEVEL_ALL`, or one level as text.
        self.inv_level_var = None
        self.inv_level_combo = None
        self.inv_include_uncommon_var = None
        self.inv_only_assigned_presets_var = None
        self.inv_only_assigned_check = None
        self.inv_use_log_filters_var = None

        # Inventory display state
        self.inv_tree = None
        # Default sort: potential descending. Lets the user immediately see
        # the highest-ceiling fragments without clicking a column.
        self.inv_sort_col = "potential"
        self.inv_sort_reverse = True
        self.inv_filtered_data = []
        # Counts `_score_rows` calls, so bands a superseded refresh left
        # to `_finish_bands` stop being worked out.
        self._band_generation = 0
        self._no_presets = True

        # Every tip on this tab: the Sets filter's bonus descriptions,
        # and the two Highest columns' headings. The headings are driven
        # from `_on_tree_motion` rather than bound, a heading being no
        # widget, but they are the same tip in the same colours.
        self._set_tooltip = Tooltip(self.colors)

        # Which heading the pointer was last over, so crossing between
        # two of them re-arms the delay and staying on one does not.
        self._last_tooltip_col = None

        # Frame for set checkboxes (populated dynamically)
        self.inv_set_frame_inner = None

        # Label below the Slots frame naming the active scoring weights
        # (preset name, or Default / Custom). Filled in setup_ui.
        self.active_preset_label = None

        # Frames for the Main Stats filter (populated in setup_ui).
        self.inv_main_stat_frame_inner = None
        self.inv_main_unknown_frame = None  # row container for unknowns; hidden if empty.

        # Set when a refresh was skipped because another tab was
        # showing; the next time this one is shown, it catches up. See
        # `refresh_inventory`.
        self._stale = False

        self.setup_ui()
        self.when_shown(self._on_shown)

    def _on_shown(self):
        """Catch up on a refresh skipped while this tab was hidden."""
        if self._stale:
            self.refresh_inventory()

    def setup_ui(self):
        """Setup the Inventory tab UI."""
        # Build two fonts for the Main Stats filter checkboxes:
        #   - normal: a copy of TkDefaultFont so it matches surrounding widgets
        #   - strike: the same font with overstrike enabled
        # We use tk.Checkbutton (not ttk) for those rows specifically because
        # ttk styles' font configuration is unreliable across themes — vista
        # and others ignore overstrike. tk.Checkbutton honors `font` directly.
        try:
            default = tkfont.nametofont("TkDefaultFont")
            self._mainstat_font = tkfont.Font(font=default)
            self._mainstat_strike_font = tkfont.Font(font=default)
            self._mainstat_strike_font.configure(overstrike=1)
        except Exception:
            # Last-resort fallback — explicit family/size shouldn't be needed,
            # but if the named-font lookup fails, plain tuples still work.
            self._mainstat_font = ("TkDefaultFont", 9)
            self._mainstat_strike_font = ("TkDefaultFont", 9, "overstrike")

        filter_frame = ttk.Frame(self.frame)
        # spacing: content frame -> content frame -- frame, frame ↔↕
        # spacing: tab list -> first element -- tab, frame ↕
        # This tab has no main_frame wrapper -- filter_frame and tree_frame
        # pack straight into self.frame -- so the outer pads carry the whole
        # distance to the window edge themselves, where other tabs split it
        # across two nesting levels. The filter LabelFrames still get half
        # from here and half from slot_col/set_frame/main_frame/opt_frame
        # below.
        filter_frame.pack(fill=tk.X, padx=px(2), pady=px((3, 2)))

        # ----- Slots filter -----------------------------------------------
        # The Slots frame shares a vertical column with the active-preset
        # label so the label sits directly beneath it.
        slot_col = ttk.Frame(filter_frame)
        # spacing: content frame -> content frame -- frame, frame ↔
        # The leading half ends the run filter_frame's 2 began: a pad
        # that does takes `px_after`, so the gap is scaled once.
        slot_col.pack(side=tk.LEFT, padx=(px_after(2, 2), px(2)),
                      anchor=tk.N)

        # spacing: border edge -> first non-button element -- panel, checkbox ↔↕
        slot_frame = ttk.LabelFrame(slot_col, text="Slots", padding=px((0, 2, 0, 3)))
        slot_frame.pack(fill=tk.X)

        slot_inner = ttk.Frame(slot_frame)
        slot_inner.pack()

        # Left col: 3,2,1 (top->bottom). Right col: 4,5,6 (top->bottom).
        left_slots = [3, 2, 1]
        right_slots = [4, 5, 6]
        for row, (left_slot, right_slot) in enumerate(zip(left_slots, right_slots, strict=True)):
            for col, slot_num in [(0, left_slot), (1, right_slot)]:
                slot_name = EQUIPMENT_SLOTS[slot_num]
                var = tk.BooleanVar(value=True)
                self.inv_slot_vars[slot_num] = var
                # spacing: element and its label ↔ element and its label -- checkbox, checkbox ↔
                # spacing: checkbox/slider ↕ checkbox/slider rows -- checkbox, checkbox ↕
                # The pady is LEADING only, so the first row's gap
                # upward stays the border-edge rule's and the last adds
                # nothing above the All/None row.
                make_checkbox(
                    slot_inner, self.colors, text=slot_name, variable=var,
                    command=lambda n=slot_num: self._on_slot_toggle(n)
                ).grid(row=row, column=col, sticky=tk.W,
                       padx=px(2),
                       pady=px((0 if row == 0 else 3, 0)))

        make_all_none_row(slot_frame, self.select_all_slots,
                          self.select_no_slots)

        # Under the panel: the active preset on the left, the Level
        # filter on the right, both their tops on one line.
        under = ttk.Frame(slot_col)
        # spacing: panel ↕ unrelated label -- panel, label ↕
        # The leading pad is the whole lever: the trailing side has
        # nothing below it in this column.
        under.pack(fill=tk.X, pady=px((5, 0)))
        under.columnconfigure(0, weight=1)

        # Which scoring weights the GS / Potential columns are computed
        # against. A long preset name wraps rather than widening this
        # column, which would push the Sets and Main Stats filters to
        # the right -- see `_fit_preset_wrap`.
        # spacing: content frame -> content frame -- frame, label ↔
        # NEGATIVE, and it has to be: the label's left edge already sits
        # where the panel's border does, which is the rule's 4 -- but a
        # ttk.Label insets its own text inside that, so the INK the rule
        # is measured to lands three further right. Padding is the only
        # lever that reaches inside the widget. Safe here where it is
        # not on a LabelFrame, whose own border a negative eats.
        self.active_preset_label = ttk.Label(
            under, text="Preset: Default",
            foreground=self.colors["fg_dim"],
            wraplength=px(205), justify=tk.LEFT,
            padding=px((PRESET_LABEL_TRIM, 0, 0, 0)),
        )
        self.active_preset_label.grid(row=0, column=0, sticky=tk.NW)

        # The Level filter, its caption over its dropdown and both
        # flush with the panel's right border.
        level_col = ttk.Frame(under)
        level_col.grid(row=0, column=1, sticky=tk.NE)
        # spacing: content frame -> content frame -- label, panel ↔
        # The caption's own text inset, cancelled on the RIGHT so its
        # ink ends where the dropdown's border does. See
        # `PRESET_LABEL_TRIM`.
        # spacing: title above, element below -- label, dropdown ↕
        ttk.Label(level_col, text="Level:",
                  padding=px((0, 0, PRESET_LABEL_TRIM, 0))).pack(
            anchor=tk.E)
        self.inv_level_var = tk.StringVar(value=LEVEL_ALL)
        self.inv_level_combo = ttk.Combobox(
            level_col, textvariable=self.inv_level_var,
            values=LEVEL_CHOICES, width=3, state="readonly")
        # spacing: content frame -> content frame -- dropdown, panel ↔
        # No pad of its own: `slot_col`'s and the Sets panel's make
        # the 4, the same as between the two panels above.
        self.inv_level_combo.pack(anchor=tk.E)
        self.inv_level_combo.bind("<<ComboboxSelected>>",
                                  lambda _e: self.refresh_inventory())
        bind_combobox_nav(self.inv_level_combo)

        # The preset name wraps short of the Level filter, at whatever
        # width the panel above takes.
        self._slot_frame = slot_frame
        self._level_col = level_col
        slot_frame.bind("<Configure>", self._fit_preset_wrap, add="+")
        self._fit_preset_wrap()

        # ----- Sets filter -----------------------------------------------
        # spacing: border edge -> first non-button element -- panel, checkbox ↔↕
        set_frame = ttk.LabelFrame(filter_frame, text="Sets", padding=px((0, 2, 0, 3)))
        # spacing: content frame -> content frame -- frame, frame ↔
        set_frame.pack(side=tk.LEFT, padx=(px_after(2, 2), px(2)),
                       anchor=tk.N)

        self.inv_set_frame_inner = ttk.Frame(set_frame)
        self.inv_set_frame_inner.pack()

        make_all_none_row(set_frame, self.select_all_sets,
                          self.select_no_sets)

        # What stands right of the Sets panel: Main Stats, the options
        # beside it, and the Units rows under both. A grid, so the rows
        # can run on under the options rather than widen the panel; the
        # options span both grid rows, which centres them as before.
        right_col = ttk.Frame(filter_frame)
        right_col.pack(side=tk.LEFT, fill=tk.Y)
        right_col.rowconfigure(1, weight=1)

        # ----- Main Stats filter -----------------------------------------
        # spacing: border edge -> first non-button element -- panel, checkbox ↔↕
        main_frame = ttk.LabelFrame(right_col, text="Main Stats", padding=px((0, 2, 0, 3)))
        # spacing: content frame -> content frame -- frame, frame ↔
        # Trailing 0, so this panel's two sides answer to two rules
        # without sharing a lever: what follows it is not another panel
        # but the options column, whose distance from this border is
        # bought on `opt_frame` below.
        main_frame.grid(row=0, column=0, sticky=tk.N,
                        padx=(px_after(2, 2), px(0)))

        self.inv_main_stat_frame_inner = ttk.Frame(main_frame)
        self.inv_main_stat_frame_inner.pack(anchor=tk.W)

        # spacing: checkbox/slider ↕ checkbox/slider rows -- checkbox, checkbox ↕
        # spacing: checkbox row -> checkbox row (small division) -- checkbox, checkbox ↕
        # Build the fixed layout. Every checkbox starts checked & enabled --
        # availability is then refined by _refresh_main_stat_availability().
        #
        # Row 0 takes no top pad: its gap upward is the frame-edge rule,
        # not a row gap. The rest take the row pitch, and the two rows that
        # start a new "stat family" (Crit%/CritDMG%, then
        # Passion%/Justice%/Order%) take the wider division instead.
        #
        # These are LEVERS, not rendered distances, and neither row-pitch
        # rule is in the spacing audit yet -- so the gaps they produce are
        # asserted, not measured. Measure before trusting them.
        ROW_TOP_PAD = {1: 9, 2: 9}
        for row_idx, row_labels in enumerate(MAIN_STAT_LAYOUT):
            extra_top = 0 if row_idx == 0 else ROW_TOP_PAD.get(row_idx, 3)
            for col_idx, label in enumerate(row_labels):
                var = tk.BooleanVar(value=True)
                self.inv_main_stat_vars[label] = var
                cb = self._make_mainstat_checkbutton(
                    self.inv_main_stat_frame_inner, label, var
                )
                # spacing: element and its label ↔ element and its label -- checkbox, checkbox ↔
                # Asymmetric, and the LEADING half is the fixed one: the
                # first column's left pad is what the panel's registered
                # left inset is measured from, so the column gap has to
                # be bought on the trailing side alone.
                cb.grid(row=row_idx, column=col_idx, sticky=tk.W,
                        padx=px((2, 2)),
                        pady=px((extra_top, 0)))
                self.inv_main_stat_checks[label] = cb

        # Reserve a row below the layout for unknown main stats. Hidden until
        # populated; populate_set_filters() repopulates this every load.
        unknown_row = len(MAIN_STAT_LAYOUT)
        self.inv_main_unknown_frame = ttk.Frame(self.inv_main_stat_frame_inner)
        self.inv_main_unknown_frame.grid(
            row=unknown_row, column=0, columnspan=10, sticky=tk.W
        )
        # Empty by default; widgets get added dynamically. Taken OUT of
        # the grid until it has some: an empty ttk.Frame still requests
        # 1x1, and that pixel sits between the lowest checkbox and the
        # All/None row, which is where the panel read 1px wider than the
        # other three. `grid_remove` keeps its row and column, so
        # `grid()` alone puts it back.
        self.inv_main_unknown_frame.grid_remove()

        make_all_none_row(main_frame, self.select_all_main_stats,
                          self.select_no_main_stats)

        # Initial availability sync (all slots checked at startup → everything on).
        self._refresh_main_stat_availability()

        # ----- Options ---------------------------------------------------
        opt_frame = ttk.Frame(right_col)
        # spacing: border edge -> first non-button element -- panel, checkbox ↔
        # spacing: content frame -> content frame -- frame, frame ↔
        # LEADING is the lever for every checkbox in this column at
        # once: they are packed at one anchor with no padding of their
        # own, so the Main Stats border sees one distance rather than
        # four. It buys 2 of the 4; the other 2 is the checkbox's own
        # inset, which no padding reaches.
        #
        # TRAILING runs to the window edge, and answers to the other
        # rule -- the two sides are stated apart so neither nudge moves
        # the other.
        # The trailing half ends the run filter_frame's 2 began.
        opt_frame.grid(row=0, column=1, rowspan=2,
                       padx=(px(2), px_after(2, 2)))

        self.inv_unequipped_var = tk.BooleanVar(value=False)
        make_checkbox(opt_frame, self.colors, text="Unequipped Only",
                      variable=self.inv_unequipped_var,
                      command=self.refresh_inventory).pack(anchor=tk.W)

        # "Include Uncommon" defaults to OFF, so the list shows only Rare+
        # fragments unless the user opts in.
        self.inv_include_uncommon_var = tk.BooleanVar(value=False)
        # spacing: checkbox/slider ↕ checkbox/slider rows -- checkbox, checkbox ↕
        # A pad each, and they differ because the rows are not the same
        # height: a checkbox whose label wraps onto a second line starts
        # its ink lower inside its own box, so the gap above it arrives
        # part-paid and takes no pad at all. The rule is about the
        # PAINTED distance, so the levers have to differ for the rows to
        # read alike.
        make_checkbox(opt_frame, self.colors, text="Include Uncommon",
                      variable=self.inv_include_uncommon_var,
                      command=self.refresh_inventory).pack(
                          anchor=tk.W, pady=px((3, 0)))

        # Restricts the new "Highest GS" column to only consider presets that
        # are currently assigned to characters in the Combatants tab. Useful
        # when many presets exist but only a few are actually in use.
        self.inv_only_assigned_presets_var = tk.BooleanVar(value=False)
        # Two-line label -- text after the colon drops to the second line.
        # Greyed out while Upgrade Log Settings is on: see
        # `_sync_assigned_only`.
        self.inv_only_assigned_check = make_checkbox(
            opt_frame, self.colors,
            text="Highest GS/Potential:\nAssigned Presets Only",
            variable=self.inv_only_assigned_presets_var,
            command=self.refresh_inventory)
        # spacing: checkbox/slider ↕ checkbox/slider rows -- checkbox, checkbox ↕
        self.inv_only_assigned_check.pack(anchor=tk.W, pady=px((0, 0)))

        # The same question the Capture tab's Upgraded line asks, asked of
        # these two columns. Remembered, because it changes what every
        # score in the list MEANS and re-checking it every launch would
        # be the common case.
        sm = self.context.settings_manager
        self.inv_use_log_filters_var = tk.BooleanVar(
            value=bool(sm.get(INV_USE_LOG_FILTERS_KEY, False))
            if sm is not None else False)
        # spacing: checkbox/slider ↕ checkbox/slider rows -- checkbox, checkbox ↕
        make_checkbox(opt_frame, self.colors,
                      text="Highest GS/Potential:\nUpgrade Log Settings",
                      variable=self.inv_use_log_filters_var,
                      command=self._on_use_log_filters_toggle).pack(
                          anchor=tk.W, pady=px((0, 0)))
        self._sync_assigned_only()

        self._build_units_rows(right_col)

        # ----- Treeview ---------------------------------------------------
        tree_frame = ttk.Frame(self.frame)
        # spacing: content frame -> content frame -- frame, frame ↔↕
        # Twice the other tabs' value, because the Treeview is packed
        # directly inside with no padding of its own: this frame supplies
        # the whole edge gap rather than half of it.
        # The leading pady ends the run filter_frame's trailing 2 began.
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=px(4),
                        pady=(px_after(2, 2), px(4)))

        inv_cols = ("slot", "set", "main", "lvl", "sub1", "sub2", "sub3", "sub4",
                    "gs", "potential", "equipped", "highest_gs", "highest_potential")
        self.inv_tree = ttk.Treeview(tree_frame, columns=inv_cols, show="headings", height=25)

        # Level sits between Main and the substats as a visual divider --
        # Main and the four Sub cells render in the same "Name value"
        # shape, so without a break between them the eye reads Main as a
        # fifth substat.
        col_defs = [("slot", "Slot", 90), ("set", "Set", 140),
                    ("main", "Main", 90), ("lvl", "Level", 60),
                    ("sub1", "Sub1", 99), ("sub2", "Sub2", 99),
                    ("sub3", "Sub3", 99), ("sub4", "Sub4", 99), ("gs", "GS", 20),
                    ("potential", "Potential", 60), ("equipped", "Equipped", 67),
                    ("highest_gs", "Highest GS", 67),
                    ("highest_potential", "Highest Potential", 369)]
        spans = px_spans([w for _col, _txt, w in col_defs])
        for (col, txt, _w), w in zip(col_defs, spans, strict=True):
            # Text-ish cells (slot/set/main/subs/equipped) are left-aligned;
            # numeric/short columns (lvl, gs, potential, highest_gs) stay
            # centered. highest_potential joins the left-aligned group
            # because its "60-100 [preset]" format reads more naturally
            # flush-left than centered.
            #
            # The HEADING takes the same anchor as its column: a heading
            # defaults to centred whatever the cells below it do, which
            # leaves a left-aligned column with its title floating over
            # the middle of it.
            anchor = (tk.W if col in ["slot", "set", "main", "sub1", "sub2",
                                      "sub3", "sub4", "equipped",
                                      "highest_potential"]
                      else tk.CENTER)
            self.inv_tree.heading(col, text=txt, anchor=anchor,
                                  command=lambda c=col.lower(): self.sort_inventory(c))  # noqa: B008 -- binds this column
            # Highest Potential is the ONLY stretching column, so every
            # pixel the window gains lands there instead of being shared
            # out across thirteen columns that were each sized to their
            # content. Left to Tk's default every column stretches.
            self.inv_tree.column(col, width=w, anchor=anchor,
                                 stretch=(col == "highest_potential"))

        inv_scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.inv_tree.yview)
        self.inv_tree.configure(yscrollcommand=inv_scroll.set)
        # The scrollbar first (`docs/ui_runtime.md`): a list packed
        # before it takes its width wherever the list is too wide.
        inv_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.inv_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Hook up the column-header tooltip system (only Highest GS has a
        # tooltip currently; others can be added by extending _column_tooltip_text).
        self._inv_cols = inv_cols
        self.inv_tree.bind("<Motion>", self._on_tree_motion)
        self.inv_tree.bind("<Leave>", lambda e: self._set_tooltip.hide())

        # **Filled here as well as on every load.** The set list comes
        # from the game data, not from the snapshot -- only the `(n)`
        # counts need one -- so it can be laid out before any data
        # arrives. Left until the first load, the Sets panel opened as
        # an empty box a fraction of its real width on a fresh install,
        # and every panel beside it sat at the wrong size with it.
        self.populate_set_filters()

    # ----- Units rows ----------------------------------------------------

    def _build_units_rows(self, parent):
        """The two rows under Main Stats: a column of right-aligned
        figures, so the two last digits line up, and the words after
        each. Filled by `_refresh_units`."""
        rows = ttk.Frame(parent)
        # spacing: panel ↕ unrelated label -- panel, label ↕
        # spacing: content frame -> content frame -- frame, label ↔
        # The leading pad is Main Stats' own, so the rows start at its
        # border.
        rows.grid(row=1, column=0, columnspan=2, sticky=tk.NW,
                  padx=(px_after(2, 2), px(0)),
                  pady=px((UNITS_ROWS_DROP, 0)))
        # `PRESET_LABEL_TRIM`: the figure's ink, not its box, starts at
        # the border.
        self.units_needed_label = ttk.Label(
            rows, text="", padding=px((PRESET_LABEL_TRIM, 0, 0, 0)))
        self.units_spare_label = ttk.Label(
            rows, text="", padding=px((PRESET_LABEL_TRIM, 0, 0, 0)))
        words = ttk.Frame(rows)
        # NOT padding between two elements: one sentence in two colours,
        # each label giving back its side of a label's own inset.
        self.units_needed_words = ttk.Label(
            words, text="", padding=px((0, 0, -UNITS_WORDS_JOIN, 0)))
        self.units_core_words = ttk.Label(
            words, text="", foreground=RARITY_COLORS[UNITS_CORE_RARITY],
            padding=px((-UNITS_WORDS_JOIN, 0, 0, 0)))
        self.units_needed_words.pack(side=tk.LEFT)
        self.units_core_words.pack(side=tk.LEFT)
        self.units_spare_words = ttk.Label(rows, text="")
        self.units_needed_label.grid(row=0, column=0, sticky=tk.E)
        words.grid(row=0, column=1, sticky=tk.W)
        # spacing: label row -> label row -- label, label ↕
        # No pad: a label's own height is the rule's distance.
        self.units_spare_label.grid(row=1, column=0, sticky=tk.E)
        self.units_spare_words.grid(row=1, column=1, sticky=tk.W)

    def _refresh_units(self):
        """Read the two rows off the loaded snapshot. Every fragment
        held counts, whatever the filters show: blank with none."""
        fragments = [(f.rarity_num, f.level) for f in self.optimizer.fragments]
        if not fragments:
            for label in (self.units_needed_label, self.units_needed_words,
                          self.units_core_words, self.units_spare_label,
                          self.units_spare_words):
                label.config(text="")
            return
        read = fragment_costs.reading(
            fragments, item_amounts.held(self.optimizer.raw_data),
            game_client.known_fragment_costs(),
            game_client.known_limits().get("unit_drop"))
        self.units_needed_label.config(text=f"{read.needed:,}")
        self.units_needed_words.config(text=UNITS_NEEDED_WORDS)
        self.units_core_words.config(text=UNITS_CORE_WORDS)
        self.units_spare_label.config(
            text=f"{read.spare:,}",
            foreground=self.colors["red" if read.spare < 0 else "green"])
        self.units_spare_words.config(
            text=UNITS_SPARE_WORDS if read.spare >= 0
            else UNITS_SHORT_WORDS if read.runs is None
            else UNITS_RUNS_WORDS % f"{read.runs:,}")

    # ----- Slot filter ---------------------------------------------------

    def _on_slot_toggle(self, slot_num):
        """When a slot toggles, sync the Main Stats filter availability and refresh."""
        self._refresh_main_stat_availability()
        self.refresh_inventory()

    def select_all_slots(self):
        for var in self.inv_slot_vars.values():
            var.set(True)
        self._refresh_main_stat_availability()
        self.refresh_inventory()

    def select_no_slots(self):
        for var in self.inv_slot_vars.values():
            var.set(False)
        self._refresh_main_stat_availability()
        self.refresh_inventory()

    # ----- Set filter ----------------------------------------------------

    def select_all_sets(self):
        for var in self.inv_set_vars.values():
            var.set(True)
        self.refresh_inventory()

    def select_no_sets(self):
        for var in self.inv_set_vars.values():
            var.set(False)
        self.refresh_inventory()

    def populate_set_filters(self):
        """Populate set filter checkboxes.

        Shows ALL game sets (even those the current snapshot owns none of),
        ordered like the Optimizer tab -- 4-piece sets first, then 2-piece,
        alphabetical within each. Each label shows the number of that set
        currently owned in brackets, e.g. "Storm Caller (3)". A set the
        program has no entry for is listed by the game client's name
        (`sets.named_sets`); one nothing names, present in the data, is
        appended by its number after the rest, so it remains filterable.
        Laid out in 5 columns.

        Preserves selection state across reloads -- if a set was unchecked
        before a live update, it stays unchecked. New sets default to checked.
        """
        # Count how many of each set the current snapshot owns (by set_name).
        # BEFORE anything is destroyed: the counts are what the labels
        # show, so they are also what says whether a rebuild is needed.
        owned_counts: dict = {}
        for f in self.optimizer.fragments:
            owned_counts[f.set_name] = owned_counts.get(f.set_name, 0) + 1

        # Every set a name is known for, each by the name its fragments
        # carry (`set_name`), ordered 4pc-first then 2pc, alpha within.
        name_pieces = {set_name_of(sid): set_pieces(sid)
                       for sid in named_sets()}
        set_names = sorted(name_pieces,
                           key=lambda n: (-(name_pieces[n] or 0), n.lower()))

        # Append unknown numeric set IDs seen in the data but named by
        # nothing.
        unknown_numeric = sorted(
            (n for n in owned_counts if n not in name_pieces and n.isdigit()),
            key=int,
        )
        set_names.extend(unknown_numeric)

        # **Nothing visible has changed, so nothing is rebuilt.** Both
        # load paths call this, and the live one fires on every snapshot
        # save -- a login burst is several in a few seconds. Each call
        # destroyed every checkbox in the panel and built it again, and
        # what the user saw was the panel blinking.
        #
        # The signature is every cell's own text: the set names in the
        # order they are laid out, each with the count beside it. The
        # column widths are measured off those counts and the column
        # COUNT is fixed at five, so nothing else about the layout can
        # move while this holds still. Check states are not in it --
        # they live in the vars, and skipping the rebuild leaves them
        # exactly where they were.
        drawn = tuple((name, owned_counts.get(name, 0)) for name in set_names)
        if drawn == getattr(self, "_set_filter_drawn", None) and self.inv_set_vars:
            # The unknown mains are a different panel with different
            # inputs and its own gate; it is not what this one skipped.
            self.populate_unknown_main_stats()
            return
        self._set_filter_drawn = drawn

        # Snapshot current selection state before tearing down widgets.
        previous = {name: var.get() for name, var in self.inv_set_vars.items()}
        for widget in self.inv_set_frame_inner.winfo_children():
            widget.destroy()
        self.inv_set_vars.clear()

        # Each logical column uses TWO grid columns: column 2c holds the
        # proportional-font Checkbutton (set name), column 2c+1 holds the
        # "(N)" count Label. Because grid sizes column 2c to its OWN widest
        # name, the count sits just past the longest name IN THAT COLUMN
        # (not a global max) -- so the gap is variable per set and no column
        # has its counts stranded far from short names. The count Label is
        # width=count_w + anchor=E so the brackets stay right-aligned within
        # the count column. Clicking the count toggles the box too.
        # The 2-piece (and unknown) sets start on a fresh row below the
        # 4-piece sets, separated by a small gap.
        ncols = 5
        # set_names is already ordered 4pc -> 2pc -> unknown, so a stable
        # split preserves the alphabetical ordering within each group.
        four_names = [n for n in set_names if name_pieces.get(n) == 4]
        rest_names = [n for n in set_names if name_pieces.get(n) != 4]
        # The count cell width is computed PER LOGICAL COLUMN, not as a
        # global maximum. Columns whose counts are all short (e.g.
        # single-digit "(N)") don't get padded out to the widest count's
        # char width -- their bracketed numbers sit tight against each
        # column's longest name. The four_names / rest_names slices match
        # the row-major fill order used below (i % ncols).
        # In PIXELS, and the label carries no `width=` of its own. A
        # character count is a multiple of the font's average width and
        # the text is not, and `anchor=tk.E` puts the whole difference on
        # the LEFT -- which is the side the gap from the set name is
        # measured on. A `width=` in characters spends about 4px there.
        def _col_count_px(c):
            col_sets = four_names[c::ncols] + rest_names[c::ncols]
            texts = [f"({owned_counts.get(n, 0)})" for n in col_sets]
            return column_px(texts or ["(0)"])
        col_count_widths = [_col_count_px(c) for c in range(ncols)]
        # NOT through `px()`: `column_px` MEASURES the text, so the
        # width has already grown with the font scaling. And not named
        # `px` either -- that shadows the scaling helper this module
        # imports, and the shadow only raises when this runs.
        for c, count_width in enumerate(col_count_widths):
            self.inv_set_frame_inner.grid_columnconfigure(
                c * 2 + 1, minsize=count_width)

        def _add_set_cell(set_name, row, logical_col, top_pad):
            count = owned_counts.get(set_name, 0)
            var = tk.BooleanVar(value=previous.get(set_name, True))
            self.inv_set_vars[set_name] = var
            base_col = logical_col * 2
            # spacing: border edge -> first non-button element -- panel, checkbox ↔
            # spacing: checkbox row -> checkbox row (small division) -- checkbox, checkbox ↕
            # (the leading padx feeds the panel's left inset; top_pad is
            # the divider between the 4-piece and 2-piece groups)
            # A two-Element set reads left-to-right in the order it lists
            # them: the NAME takes the left Element, the count takes the
            # right. A one-Element set uses it for both; a set with no
            # Element stays on the default foreground.
            #
            # The checkbox goes with the name rather than the count,
            # because Tk draws a Checkbutton's tick in `fg` -- the same
            # option that colours its text. Giving the indicator a third
            # colour means splitting it into a text-less Checkbutton plus
            # a Label, the way the Optimizer's Set Configuration rows do.
            sid = set_named(set_name)
            elements = (SETS.get(sid) or {}).get("elements") or []
            left = ATTRIBUTE_COLORS.get(
                elements[0] if elements else None, self.colors["fg"])
            right = ATTRIBUTE_COLORS.get(
                elements[-1] if elements else None, self.colors["fg"])
            cb = make_checkbox(
                self.inv_set_frame_inner, self.colors, text=set_name,
                variable=var, command=self.refresh_inventory, fg=left,
                # `padx=0` rather than `compact=True`: the whole)
                # set-to-count gap was this widget's own internal padx,
                # and compact zeroes pady with it -- which shortened
                # every row and pushed the All/None row a pixel further
                # from the block. Only the horizontal half was wanted.
                padx=px(0),
            )
            cb.grid(row=row, column=base_col, sticky=tk.W,
                    padx=px((3, 0)), pady=px((top_pad, 0)))
            # The count label gets a fixed width (per-column max, see
            # col_count_widths) with anchor=E so the closing brackets line
            # up right-aligned within the count column.
            cnt = ttk.Label(self.inv_set_frame_inner, text=f"({count})",
                            foreground=right, anchor=tk.E)
            # spacing: border edge -> first non-button element -- label, panel ↔
            # spacing: element and its label ↔ element and its label -- label, checkbox ↔
            # spacing: label ↔ its element -- checkbox, label ↔
            # The last logical column has no neighbour, so its trailing pad
            # is the one feeding the panel's RIGHT inset, together with the
            # label's own trailing inset.
            #
            # The LEADING pad is the gap from the set name, and it can
            # only ever grow it: Tk rejects a negative, so a tighter gap
            # would have to come off the per-column count width instead.
            cnt.grid(row=row, column=base_col + 1, sticky=tk.E,
                     padx=px((1, 2)),
                     pady=px((top_pad, 0)))
            # Clicking the count toggles the checkbox too (the count label
            # isn't part of the Checkbutton's own hit area).
            cnt.bind(
                "<Button-1>",
                lambda _e, v=var: (v.set(not v.get()), self.refresh_inventory()),
            )
            # The set's bonus, as the Optimizer's Set Configuration rows
            # show it. Bound to the checkbox AND the count, because Tk
            # fires Leave on a container as the pointer crosses onto a
            # child, so binding the grid would flicker. A set the program
            # has no entry for goes by the game client's name and words
            # (`sets.set_name`). Guarded: an empty tooltip is a bare box.
            tip = set_bonus(sid) if sid is not None else ""
            if tip:
                # The set NAME carries it, not the count beside it: the
                # count is a figure, and underlining one says something
                # about the number rather than about the set.
                self._set_tooltip.bind(cb, tip)

        # spacing: checkbox row -> checkbox row (small division) -- checkbox, checkbox ↕
        # What a row on the far side of the division adds ON TOP of the
        # ordinary pitch below, not instead of it.
        SET_GROUP_GAP = 9
        for i, set_name in enumerate(four_names):
            _add_set_cell(set_name, i // ncols, i % ncols,
                          0 if i < ncols else 3)
        four_rows = (len(four_names) + ncols - 1) // ncols
        for j, set_name in enumerate(rest_names):
            r = four_rows + j // ncols
            # As in the Optimizer's Set Configuration: the division
            # belongs to this group's FIRST row only, and every row
            # after it takes the ordinary pitch.
            top = SET_GROUP_GAP if j < ncols else 3
            _add_set_cell(set_name, r, j % ncols, top)

        # Hold the panel to its floor. See `SETS_PANEL_MIN_W`: the
        # shortfall goes on the LAST count column, the one with nothing
        # to its right, so widening it moves no checkbox.
        self.inv_set_frame_inner.update_idletasks()
        short = (px(SETS_PANEL_MIN_W)
                 - self.inv_set_frame_inner.winfo_reqwidth())
        last = (ncols - 1) * 2 + 1
        if short > 0:
            self.inv_set_frame_inner.grid_columnconfigure(
                last, minsize=col_count_widths[ncols - 1] + short)
        # Read by checks/check_ui_scales: this minsize can be a floor less
        # a measured width, which grows by no fixed ratio. Marked whether
        # or not the floor binds HERE, because the text grows by less
        # than the floor does: it can bind at 200% and not at 100%, and
        # the check's two builds have to be the same tree.
        self.inv_set_frame_inner.measured_columns = {last}

        # Also rebuild unknown main-stat checkboxes for the data we just loaded.
        self.populate_unknown_main_stats()

    # ----- Main Stats filter ---------------------------------------------

    def select_all_main_stats(self):
        for label, var in self.inv_main_stat_vars.items():
            # Only check if currently enabled (greyed-out ones stay unchecked).
            if str(self.inv_main_stat_checks[label].cget("state")) != "disabled":
                var.set(True)
        for var in self.inv_unknown_main_stat_vars.values():
            var.set(True)
        self.refresh_inventory()

    def select_no_main_stats(self):
        for var in self.inv_main_stat_vars.values():
            var.set(False)
        for var in self.inv_unknown_main_stat_vars.values():
            var.set(False)
        self.refresh_inventory()

    def populate_unknown_main_stats(self):
        """Rebuild the unknown-main-stats row from currently loaded fragments.

        An unknown main is one whose canonical name isn't in either:
          - MAIN_STAT_DISPLAY (the 11 stats shown in the filter), nor
          - the always-pass list ("Flat ATK", "Flat DEF", "Flat HP" — slot
            1/2/3 mains, which are excluded from the filter UI by design and
            always pass through).

        Surviving unknowns are listed by their raw stat string. Selection
        state is preserved across reloads.
        """
        # Stats that should NEVER appear in the filter, even when present in
        # the data: the 11 displayed mains (always shown) and the three flat
        # slot 1/2/3 mains (always pass through, never shown).
        known = {c for _, c in MAIN_STAT_DISPLAY}
        known.update({"Flat ATK", "Flat DEF", "Flat HP"})

        seen_unknown = set()
        for f in self.optimizer.fragments:
            if f.main_stat and f.main_stat.name not in known:
                seen_unknown.add(f.main_stat.name)

        # **Worked out before anything is destroyed**, because it is what
        # decides whether anything should be. This row is rebuilt on
        # every load and every live update, and the stats in it change
        # only when a fragment with a main nothing names arrives or
        # leaves -- so the same row was torn down and rebuilt several
        # times per login burst for no change at all.
        drawn = tuple(sorted(seen_unknown))
        if drawn == getattr(self, "_unknown_mains_drawn", None):
            return
        self._unknown_mains_drawn = drawn

        for widget in self.inv_main_unknown_frame.winfo_children():
            widget.destroy()

        # Drop vars for unknowns that no longer appear in the data.
        for stale in [k for k in self.inv_unknown_main_stat_vars if k not in seen_unknown]:
            del self.inv_unknown_main_stat_vars[stale]
            self.inv_unknown_main_stat_checks.pop(stale, None)

        # Add (or re-add) widgets for each currently-seen unknown.
        for col_idx, canonical in enumerate(sorted(seen_unknown)):
            if canonical not in self.inv_unknown_main_stat_vars:
                # New unknown: default to checked.
                self.inv_unknown_main_stat_vars[canonical] = tk.BooleanVar(value=True)
            var = self.inv_unknown_main_stat_vars[canonical]
            cb = self._make_mainstat_checkbutton(
                self.inv_main_unknown_frame, canonical, var
            )
            # spacing: element and its label ↔ element and its label -- checkbox, checkbox ↔
            # Matches the grid above it -- this row is the same block,
            # built later because its stats come from the data.
            cb.grid(row=0, column=col_idx, sticky=tk.W,
                    padx=px((2, 2)))
            self.inv_unknown_main_stat_checks[canonical] = cb

        # Back into the grid only when it holds something. NOT dead code:
        # without it the row stays removed after the first load that
        # finds an unknown stat, and the checkboxes are built but never
        # shown.
        if seen_unknown:
            self.inv_main_unknown_frame.grid()
        else:
            self.inv_main_unknown_frame.grid_remove()

    def _make_mainstat_checkbutton(self, parent, label: str, var: tk.BooleanVar):
        """One Main Stats filter checkbox. Used by both the fixed-position
        grid and the unknowns row so they look identical.

        Goes through `make_checkbox` like every other checkbox in the app.
        Two options are this panel's own: a font it swaps for a
        struck-through copy when the stat becomes unavailable, and the
        `disabledforeground` that greys the label in that state.
        """
        # spacing: border edge -> first non-button element -- panel, checkbox ↔↕
        # The helper zeroes bd and highlightthickness, which is a spacing
        # lever as well as a cosmetic one: Tk's defaults add a border and
        # focus ring outside the indicator, which would push every
        # checkbox in the panel inward.
        # The five elemental DMG% filters take their Element's colour, the
        # same map every other Element-coloured thing in the app uses. The
        # label is "Passion%", so the Element is its text minus the "%".
        colour = ATTRIBUTE_COLORS.get(label.rstrip("%"), self.colors["fg"])
        return make_checkbox(
            parent, self.colors, text=label, variable=var,
            command=self.refresh_inventory, fg=colour,
            font=self._mainstat_font,
            disabledforeground=self.colors["fg_dim"],
        )

    def _refresh_main_stat_availability(self):
        """Enable/grey-out main stat checkboxes based on which slots are checked.

        Logic:
          - "Effective slots" = currently-checked slots in {4,5,6}, OR all of
            {4,5,6} if no slots are checked at all (parity with the
            "all-or-none = no filter" semantics used everywhere else).
          - A main stat is available iff at least one effective slot lists it
            in SLOT_MAIN_STATS, read here rather than once so the game
            client's options, which land after this module loads, count.
          - Newly-available stats auto-check; newly-unavailable ones uncheck
            and disable.
          - Slots 1/2/3 are not part of this filter UI — their mains always
            pass through refresh_inventory regardless.
        """
        any_slot_checked = any(v.get() for v in self.inv_slot_vars.values())
        if any_slot_checked:
            effective_slots = {
                s for s, v in self.inv_slot_vars.items() if v.get()
            } & {4, 5, 6}
        else:
            # Zero slots checked -> treat as all slots checked.
            effective_slots = {4, 5, 6}

        available_canonical = set()
        for slot_num in effective_slots:
            available_canonical.update(SLOT_MAIN_STATS.get(slot_num, []))

        for label, canonical in MAIN_STAT_DISPLAY:
            var = self.inv_main_stat_vars[label]
            cb = self.inv_main_stat_checks[label]
            currently_disabled = str(cb.cget("state")) == "disabled"
            should_be_enabled = canonical in available_canonical

            if should_be_enabled:
                # Just became available: auto-check.
                if currently_disabled:
                    var.set(True)
                cb.configure(state="normal", font=self._mainstat_font)
            else:
                # Just became unavailable: uncheck, disable, strike-through.
                var.set(False)
                cb.configure(state="disabled", font=self._mainstat_strike_font)

    # ----- Refresh / display ---------------------------------------------

    def refresh_active_preset_label(self):
        """Update the label below the Slots frame to name the scoring
        weights currently in effect: the applied preset's name, or
        Default / Custom when no preset is applied.

        The Scoring tab owns that state, so the text is pulled from it;
        the label keeps its last text while that tab doesn't exist yet
        (this tab is built first).
        """
        if self.active_preset_label is None:
            return
        scoring_tab = getattr(self.context, "scoring_tab", None)
        if scoring_tab is None:
            return
        try:
            name = scoring_tab.active_weights_name()
        except Exception:
            return
        self.active_preset_label.config(text=f"Preset: {name}")

    def _fit_preset_wrap(self, _event=None):
        """Wrap the active preset's name short of the Level filter.

        Sized off the Slots panel rather than the row the two share:
        that row is as wide as what it holds, so a wrap sized from it
        would let a long name widen the very column it is wrapping to
        stay inside. Until the panel has a width of its own, the width
        the caption always wrapped at stands in for it."""
        width = self._slot_frame.winfo_width()
        if width <= 1:
            width = px(205)
        level = max(w.winfo_reqwidth()
                    for w in self._level_col.winfo_children())
        self.active_preset_label.config(
            wraplength=max(1, width - level - px(PRESET_TO_LEVEL_GAP)))

    def _level_matches(self):
        """The test the Level filter puts a fragment to: None for every
        level, else one that holds only at the level chosen."""
        chosen = self.inv_level_var.get() if self.inv_level_var else LEVEL_ALL
        if chosen == LEVEL_ALL:
            return None
        level = int(chosen)
        return lambda f: f.level == level

    def refresh_inventory(self):
        """Refresh inventory display based on current filter settings.

        **Skipped while another tab is showing**, and caught up when this
        one is selected. Scoring every fragment under every preset and
        rewriting the list is the costliest part of a snapshot load, a
        capture reloads after every save, and nothing outside this tab
        reads what it works out.
        """
        if self.is_hidden():
            self._stale = True
            return
        self._stale = False
        self._refresh_units()
        # The tree is NOT cleared here: _display_inventory_sorted() clears
        # it right after reading the current selection, so the highlight
        # can be restored onto the same fragments. Clearing here as well
        # would drop the selection before it could be read.
        self.refresh_active_preset_label()

        uneq_only = self.inv_unequipped_var.get()
        include_uncommon = self.inv_include_uncommon_var.get()
        min_rarity = 2 if include_uncommon else 3

        # Selected slots — zero checked is treated the same as all checked
        # (= no filter), matching the all-or-none convention used by every
        # other filter on this tab.
        slot_nums = {s for s, v in self.inv_slot_vars.items() if v.get()}
        if not slot_nums:
            slot_nums = set(range(1, 7))

        # Selected sets — all-checked or all-unchecked behaves like "no filter".
        set_names = set()
        all_sets_selected = True
        for set_name, var in self.inv_set_vars.items():
            if var.get():
                set_names.add(set_name)
            else:
                all_sets_selected = False
        if all_sets_selected or not set_names:
            set_names = None  # don't filter by set

        # Selected main stats — same semantics: all-or-none = "no filter".
        # Only enabled checkboxes (slot-relevant ones) participate in "all".
        enabled_labels = [
            lbl for lbl in self.inv_main_stat_vars
            if str(self.inv_main_stat_checks[lbl].cget("state")) != "disabled"
        ]
        checked_canonical = set()
        all_mains_checked = True
        for label in enabled_labels:
            if self.inv_main_stat_vars[label].get():
                checked_canonical.add(self.inv_main_stat_canonical[label])
            else:
                all_mains_checked = False
        # Unknowns are always enabled — include them in the all/none accounting.
        for canonical, var in self.inv_unknown_main_stat_vars.items():
            if var.get():
                checked_canonical.add(canonical)
            else:
                all_mains_checked = False
        any_main_checked = bool(checked_canonical)
        # Filter by main stat ONLY when the selection is partial.
        # (all checked -> show everything; nothing checked -> show everything)
        filter_by_main = not all_mains_checked and any_main_checked

        # ---- apply filters ----
        filtered = [f for f in self.optimizer.fragments if f.rarity_num >= min_rarity]
        filtered = [f for f in filtered if f.slot_num in slot_nums]
        if set_names:
            filtered = [f for f in filtered if f.set_name in set_names]
        if uneq_only:
            filtered = [f for f in filtered if not f.equipped_to]
        at_level = self._level_matches()
        if at_level is not None:
            filtered = [f for f in filtered if at_level(f)]

        if filter_by_main:
            # Slots 1/2/3 always pass (their mains aren't represented in the filter).
            # Slots 4/5/6 must have a main stat whose canonical name is checked.
            new_filtered = []
            for f in filtered:
                if f.slot_num in (1, 2, 3):
                    new_filtered.append(f)
                else:
                    main_name = f.main_stat.name if f.main_stat else None
                    if main_name in checked_canonical:
                        new_filtered.append(f)
            filtered = new_filtered

        self.inv_filtered_data = filtered
        self._score_rows(filtered)
        self._display_inventory_sorted()

    def _log_settings_on(self):
        """Whether the Highest columns take the Upgrade Log Settings."""
        return bool(self.inv_use_log_filters_var
                    and self.inv_use_log_filters_var.get())

    def _sync_assigned_only(self):
        """Grey out Assigned Presets Only while Upgrade Log Settings is
        on, whose Log Presets are assigned ones already. Its tick stays,
        and counts again once that box is off."""
        if self.inv_only_assigned_check is not None:
            self.inv_only_assigned_check.config(
                state=tk.DISABLED if self._log_settings_on() else tk.NORMAL)

    def _likely_potential(self):
        """Whether the Potential columns show each range's middle 80%:
        the Upgrade Log's `Show Potential's middle 80%`, which this tab
        follows while it takes the Upgrade Log Settings."""
        if not self._log_settings_on():
            return False
        sm = getattr(self.context, "settings_manager", None)
        return bool(sm is not None
                    and sm.get("upgrade_log_likely_potential", False))

    def _score_rows(self, filtered):
        """Work out what the Potential, Highest GS and Highest Potential
        columns show, onto each fragment.

        **Once a refresh, not once a sort.** Scoring every fragment
        under every preset is the costliest thing this tab does, and a
        sort changes none of it -- so `sort_inventory` reads what this
        left behind.

        **Middle-80% bands past `BAND_BUDGET_S` wait for idle time.**
        The first time, every fragment's bands are a second or more, and
        this runs on the UI thread: inside a capture's reload, and inside
        the tab's unseen layout after startup, where a click meanwhile
        is lost. A fragment whose bands are not all worked out by then
        shows `PENDING_CELL`, and `_finish_bands` works out the rest
        between events.
        """
        likely = self._likely_potential()
        self._band_generation += 1
        deadline = time.perf_counter() + BAND_BUDGET_S

        def band(f, weights, bounds):
            if time.perf_counter() < deadline:
                return compute_fragment_potential_band(f, weights, bounds)
            return cached_potential_band(f, weights, bounds)

        # The Potential column: the active weights' range, or its middle
        # 80%. Kept apart from the fragment's own cached range, which
        # the Combatants tab reads too.
        applied = {}
        applied_bounds = {}             # main stat name -> bounds
        if likely:
            scoring_tab = getattr(self.context, "scoring_tab", None)
            applied = scoring_tab.applied_weights() \
                if scoring_tab is not None else {}

        # Compute Highest GS and Highest Potential GS across custom presets
        # (or just assigned ones, if the corresponding checkbox is on).
        # Annotate each fragment with both results so the sort keys can read
        # them without recomputing.
        #
        # Bounds are per (preset, fragment's main stat) under Philosophy B,
        # so we can't pre-compute one bounds per preset. Instead we cache
        # lazily as we encounter each (preset, main_stat) combination --
        # at most P x 16 entries for P presets and 16 possible main stats.
        preset_data = self._presets_for_highest_gs()  # list[(name, weights)]
        self._no_presets = not preset_data
        bounds_cache: dict = {}  # (preset_idx, main_stat_name) -> bounds

        # The Upgrade Log Settings, if the reader asked for them. The
        # mismatch half is PER FRAGMENT -- it tests the fragment's own
        # main stat -- so it cannot be folded into `preset_data` and is
        # applied inside the loop instead. `allowed` is None when the
        # setting is off, which the loop reads as "every preset".
        allowed = self._log_filtered_preset_names()

        pending = []
        for f in filtered:
            main_name = f.main_stat.name if f.main_stat else None
            shown = (f.potential_low, f.potential_high)
            if likely:
                if main_name not in applied_bounds:
                    applied_bounds[main_name] = compute_gs_bounds(
                        applied, exclude_stat=main_name)
                shown = band(f, applied, applied_bounds[main_name])
            best_gs = float("-inf")
            best_gs_name = None
            ranked = []
            for pi, (pname, weights) in enumerate(preset_data):
                if allowed is not None and pname not in allowed(f):
                    continue
                key = (pi, main_name)
                if key not in bounds_cache:
                    bounds_cache[key] = compute_gs_bounds(
                        weights, exclude_stat=main_name
                    )
                bounds = bounds_cache[key]
                gs = compute_fragment_gs(f, weights, bounds)
                if gs > best_gs:
                    best_gs = gs
                    best_gs_name = pname
                low, high = compute_fragment_potential(f, weights, bounds)
                ranked.append((high, low, pi, pname, weights, bounds))
            # Highest Potential GS: the preset giving the highest ceiling
            # (or middle-80% top), with BOTH that ceiling AND the matching
            # floor under that same preset -- always one preset's actual
            # range, never a synthetic mix. For fully-leveled MFs the
            # high collapses to the current GS, so "preset with max high"
            # is the same as "preset with max GS".
            best = best_potential(f, ranked, likely, band)
            f.band_pending = shown is None or best is PENDING
            if f.band_pending:
                pending.append((f, ranked, applied_bounds[main_name]))
                # The full ranges, for the sort to read until then.
                shown = (f.potential_low, f.potential_high)
                best = best_potential(f, ranked, False)
            f.shown_potential = shown
            # Every preset filtered out: the fragment is one nobody
            # assigned wants, which is a 0 rather than the -inf the
            # comparisons started at.
            f.highest_preset_gs = best_gs if best_gs > float("-inf") else 0.0
            f.highest_preset_gs_name = best_gs_name
            f.highest_preset_potential_low = best[0] if best else 0.0
            f.highest_preset_potential_high = best[1] if best else 0.0
            f.highest_preset_potential_name = best[2] if best else None
        if pending:
            self.frame.after(1, self._finish_bands, pending, applied,
                             self._band_generation)

    def _finish_bands(self, pending, applied, generation):
        """Work out the bands a refresh left pending, a slice of
        `BAND_SLICE_S` at a time between events, then show them. A later
        refresh takes over: it leaves pending what it still needs."""
        if generation != self._band_generation:
            return
        stop = time.perf_counter() + BAND_SLICE_S
        while pending and time.perf_counter() < stop:
            f, ranked, bounds = pending.pop()
            f.shown_potential = compute_fragment_potential_band(
                f, applied, bounds)
            best = best_potential(f, ranked, True)
            f.highest_preset_potential_low = best[0] if best else 0.0
            f.highest_preset_potential_high = best[1] if best else 0.0
            f.highest_preset_potential_name = best[2] if best else None
            f.band_pending = False
        if pending:
            self.frame.after(1, self._finish_bands, pending, applied,
                             generation)
        elif self.is_hidden():
            self._stale = True
        else:
            self._display_inventory_sorted()

    def _display_inventory_sorted(self):
        """Display filtered inventory with current sort settings, from
        what `_score_rows` worked out."""
        # Remember the selected row(s) so the highlight can follow the same
        # FRAGMENT to wherever it lands after the refresh. Rows are keyed by
        # fragment id (see the insert below), so an upgrade that changes a
        # fragment's score -- and therefore its position under the current
        # sort -- keeps the selection on that fragment instead of leaving it
        # on whatever row index it used to occupy.
        previously_selected = self.inv_tree.selection()
        self.inv_tree.delete(*self.inv_tree.get_children())

        if not hasattr(self, 'inv_filtered_data'):
            return

        filtered = self.inv_filtered_data
        no_presets = getattr(self, "_no_presets", True)

        key_func = SORT_KEYS.get(self.inv_sort_col, SORT_KEYS["gs"])
        filtered_sorted = sorted(filtered, key=key_func, reverse=self.inv_sort_reverse)

        for f in filtered_sorted[:500]:
            # Translate stat names through DISPLAY_NAMES. A stat and its
            # value are separated by a space alone -- the colon that used
            # to sit between them read as a label in a cell that is
            # nothing but labels and values (matches the Optimizer tab).
            subs = []
            for s in f.substats[:4]:
                sub_label = DISPLAY_NAMES.get(s.name, s.name)
                subs.append(f"{sub_label} {s.format_value()}")
            while len(subs) < 4:
                subs.append("-")

            if f.main_stat:
                main_label = DISPLAY_NAMES.get(f.main_stat.name, f.main_stat.name)
                main_str = f"{main_label} {f.main_stat.format_value()}"
            else:
                main_str = "-"
            pending = getattr(f, "band_pending", False)
            low, high = f.shown_potential
            if pending:
                pot = PENDING_CELL
            else:
                pot = f"{low:.0f}-{high:.0f}" if low != high else "-"

            set_pieces = f.get_set_pieces()
            set_display = f"{f.set_name} ({set_pieces})"

            # Highest GS / Highest Potential GS: show "—" when no presets are
            # eligible (no custom presets at all, or none assigned with the
            # checkbox on). Both columns share the same eligibility.
            hgs_str = "—" if no_presets else f"{f.highest_preset_gs:.0f}"
            if no_presets:
                hpot_str = "—"
            elif pending:
                hpot_str = PENDING_CELL
            else:
                hpot_str = highest_potential_cell(
                    f.highest_preset_potential_low,
                    f.highest_preset_potential_high,
                    getattr(f, "highest_preset_potential_name", None),
                    getattr(f, "highest_preset_gs_name", None))

            # iid = the fragment's id, so a refresh can restore the selection
            # by identity. Fragments with no id fall back to Tk's generated
            # iid: never restorable, but never colliding either.
            fid = getattr(f, "id", None)
            self.inv_tree.insert(
                "", tk.END,
                iid=str(fid) if fid is not None else None,
                values=(
                    f.slot_name, set_display, main_str, f"{f.level}",
                    *subs, f"{f.gear_score:.0f}", pot,
                    f.equipped_to or "", hgs_str, hpot_str,
                ),
                tags=(f"r{f.rarity_num}",),
            )

        self.inv_tree.tag_configure("r4", foreground=RARITY_COLORS[4])
        self.inv_tree.tag_configure("r3", foreground=RARITY_COLORS[3])
        self.inv_tree.tag_configure("r2", foreground=RARITY_COLORS[2])

        # Restore the selection onto the same fragments and scroll the first
        # one back into view. Rows that got filtered out (or dropped past the
        # 500-row display cap) simply aren't restored.
        restored = [i for i in previously_selected if self.inv_tree.exists(i)]
        if restored:
            self.inv_tree.selection_set(restored)
            self.inv_tree.focus(restored[0])
            self.inv_tree.see(restored[0])

    def sort_inventory(self, col: str):
        """Sort inventory by specified column."""
        if col == self.inv_sort_col:
            self.inv_sort_reverse = not self.inv_sort_reverse
        else:
            self.inv_sort_col = col
            # First click on Highest GS sorts ascending (low scores at the
            # top) so bad fragments surface immediately — matches the column's
            # "find bad MFs" purpose. The other numeric columns still default
            # to descending on first click.
            self.inv_sort_reverse = col in ["gs", "lvl", "potential"]

        self._display_inventory_sorted()

    # =========================================================================
    # Highest GS — best score across custom (named) presets
    # =========================================================================

    def _log_filtered_preset_names(self):
        """A callable giving the preset names a fragment survives, or None.

        None when the Upgrade Log Settings checkbox is off, which the
        caller reads as "every preset" -- distinct from an empty set,
        which would mean the settings excluded them all.

        A CALLABLE because the mismatch half of those settings tests the
        fragment's own main stat, so there is no one answer for the list.
        What can be hoisted out of the loop is hoisted: the selection and
        the flags are read once here.

        **One answer per MAIN STAT AND SLOT, kept for the whole
        refresh.** The filters read nothing of a fragment but those two
        -- see `combatant_accepts_main` -- and the list asks once per
        fragment per preset, which ran them over a million times a
        refresh: most of what a capture's reload cost, and every Capture
        Log line waiting behind it. `check_upgrade_log_filters` hands the
        filters a fragment carrying nothing else, so one that starts
        reading more fails there before it can make this cache wrong.
        """
        if not self._log_settings_on():
            return None

        ctx = self.context
        selected = selected_log_presets(
            getattr(ctx, "character_preset_manager", None),
            getattr(ctx, "preset_manager", None),
            getattr(ctx, "log_presets_manager", None))
        flags = filter_flags(getattr(ctx, "settings_manager", None))
        osm = getattr(ctx, "optimizer_settings_manager", None)

        answers = {}

        def allowed(fragment):
            main = fragment.main_stat.name if fragment.main_stat else None
            key = (main, fragment.slot_num)
            if key not in answers:
                answers[key] = frozenset(
                    presets_for_fragment(fragment, selected, flags, osm))
            return answers[key]
        return allowed

    def _on_use_log_filters_toggle(self):
        """Persist the Upgrade Log Settings checkbox, then re-score."""
        sm = self.context.settings_manager
        if sm is not None:
            sm.set(INV_USE_LOG_FILTERS_KEY,
                   bool(self.inv_use_log_filters_var.get()))
        self._sync_assigned_only()
        self.refresh_inventory()

    def _presets_for_highest_gs(self):
        """Resolve the list of presets to consider for the Highest GS column.

        - All custom presets from the preset_manager (the virtual default
          weights aren't a stored preset, so they're excluded automatically).
        - If "Assigned Presets Only" is checked, narrow to just the presets
          referenced by an assignment in the character_preset_manager --
          unless Upgrade Log Settings is on, which greys that box out:
          `allowed` narrows to its Log Presets, assigned ones already.

        Returns a list of (name, weights) tuples. Bounds are NOT pre-computed
        -- under Philosophy B they depend on each fragment's main stat, so
        callers compute them lazily inside the per-fragment loop (cached
        by (preset_idx, main_stat) to avoid recomputation across fragments
        sharing the same main stat).

        Returns an empty list when there's nothing to compare against.

        Returns (name, weights) tuples (not bare weights dicts) so the
        Highest Potential column can show which preset won in brackets
        after the range.
        """
        pm = getattr(self.context, "preset_manager", None)
        if pm is None:
            return []

        names = list(pm.get_preset_names())
        if not names:
            return []

        if (self.inv_only_assigned_presets_var
                and self.inv_only_assigned_presets_var.get()
                and not self._log_settings_on()):
            cpm = getattr(self.context, "character_preset_manager", None)
            if cpm is None:
                return []
            assigned = {p for p in cpm.assignments.values() if p}
            names = [n for n in names if n in assigned]
            if not names:
                return []

        return [(name, pm.get_preset(name) or {}) for name in names]

    # =========================================================================
    # Column-header tooltips
    # =========================================================================
    #
    # Tk's Treeview has no native tooltip support on column headers, so we
    # roll our own: track which column the mouse is over, schedule a delayed
    # popup, hide it on column-change / leave / motion-out-of-heading.

    # Delay before the tooltip appears, in ms. Long enough that just passing
    # over a header doesn't trigger it, short enough that an intentional
    # hover feels responsive.
    def _column_tooltip_text(self, col_id: str):
        """Return tooltip text for the column under the mouse, or None.

        col_id is Tk's "#N" column identifier (1-based). We map it back to
        our internal column name and return the tooltip if any.
        """
        try:
            col_idx = int(col_id.lstrip("#")) - 1
        except (ValueError, AttributeError):
            return None
        if col_idx < 0 or col_idx >= len(self._inv_cols):
            return None
        col_name = self._inv_cols[col_idx]

        if col_name == "highest_gs":
            return (f"Shows the highest Gear Score out of "
                    f"{self._highest_scope()}.\n"
                    "Useful for finding bad MFs.")
        if col_name == "highest_potential":
            return (f"Shows the highest Potential Gear Score out of "
                    f"{self._highest_scope()}, and the preset it "
                    "comes from.\n"
                    "\"GS [preset]\" names the preset behind Highest GS "
                    "where that is a different one; a maxed MF shows "
                    "\"- [preset]\" with that preset.\n"
                    "Useful for finding bad MFs.")
        return None

    def _highest_scope(self):
        """The presets the Highest columns choose among, for their tips."""
        if self._log_settings_on():
            return "the presets the Upgrade Log would show"
        if (self.inv_only_assigned_presets_var
                and self.inv_only_assigned_presets_var.get()):
            return "assigned Custom Presets"
        return "all Custom Presets"

    def _on_tree_motion(self, event):
        """Track which header the mouse is over; show/hide tooltip accordingly.

        A heading is not a widget, so there is nothing to hand
        `Tooltip.bind` -- the delay is driven from here instead, off the
        column the pointer is over.
        """
        region = self.inv_tree.identify_region(event.x, event.y)
        if region != "heading":
            if self._last_tooltip_col is not None:
                self._set_tooltip.hide()
                self._last_tooltip_col = None
            return

        col_id = self.inv_tree.identify_column(event.x)
        if col_id == self._last_tooltip_col:
            return  # still on the same column; nothing to do

        # Column changed — drop any existing tooltip and schedule the new one.
        self._last_tooltip_col = col_id
        self._set_tooltip.hide()
        text = self._column_tooltip_text(col_id)
        if text is None:
            return
        self._set_tooltip.schedule(self.inv_tree, text)
