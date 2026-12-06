"""Materials tab: upgrade material by class and Element.

Three headed columns -- Combatant promotion, Partner promotion,
potential growth -- and a fourth at the far right carrying one item per
row and no words. The first and last sit at their cells' outer edges
rather than centred, so the block spans the window; the leftover width
goes to spacers between the columns, which is what keeps the gaps
across it equal.

A data row is a name, its figures, and its three tiers as icons, the
leftmost the most valuable. **The figures are ONE Text**, not a label
per number: they were most of the tab's widgets, and a tab switch
re-runs the geometry managers over every widget on the page. Its
columns are tab stops and its rows are lines -- the same move the
Combatants tab's gear cells already made.

A row's figures come from THAT ROW's three counts and no others: each
tier priced in bottom-tier equivalents and the three summed. **The pricing is the ROW's, not the tab's** -- a
promotion family runs 9/3/1 and an EXP material 20/5/1, and both spell
their top tier `Premium`.

**A `Level 50:` figure means one of two things.** On a promotion row it
is the cost of unlocking that level ceiling; on an EXP row it is the
cost of the levelling itself. Different items, different tables and
different numbers, which is why the two carry separate targets.

**Each column ends in a GENERIC item** -- one that stands in for the
bottom tier of any row in its column. It sits under the last row in the
rightmost icon position, beside a checkbox that adds its count to the
promotion rows' totals. Off by default: the stock is shared between the
rows, so adding it to each of them counts it once per row rather than
once. The EXP row is never one of them -- a Certificate raises a
ceiling and buys no exp.

Three kinds of row depart from that shape, and all of them count
something other than one item's holdings. The EXP row under each
promotion column's generic is priced in its own material. The stones
column's ADVANCED row is three figure columns wide, one per item, none
of the three substituting for another. Its GACHA row counts PULLS,
which is neither of its currencies' own unit.

Rows are pinned by their RIGHT edge for that reason: every row ends in
its icons, so one needing more room takes it on the left.

**The reserved column carries one item per row and no words.** Its
last four rows all draw the Command Delegation Module, each showing
the copies expiring inside its own window, every length of module
together (`period_items.module_expiries`) -- a period item's copies
are listed with their expiries rather than counted, so no single
number would say what is worth using today.

Two of its items instead count down to the WEEKLY RESET, which nothing
in a snapshot states: weekly stock is spent against a deadline the
clock knows and the item does not. Those captions appear inside the
last three days and only where there is enough left to be worth
spending. **Everything clock-dependent on the tab is redrawn on a
timer**, which is why the drawing of it is split out from the rest.
"""
import functools
import time
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
from pathlib import Path
from game_data import ATTRIBUTE_COLORS
from game_data.constants import item_art, rarity_plate
import period_items
import item_amounts
import weekly_reset
from ..base_tab import BaseTab
from ..utils.checkbox import make_checkbox
from ..utils.image_utils import (
    RARITY_DIR, create_blank_icon, create_icon_with_quantity,
    create_plate_icon, icon_size, preload_art,
)
from ..utils.tab_header import make_heading
from ..utils.tooltip import Tooltip
from ui.scaling import px
from views import materials as view
from views.materials import (
    ADVANCED_LABEL,
    ADVANCED_TARGETS,
    COLUMNS,
    EXP_WEIGHTS,
    GACHA_LABEL,
    GACHA_TARGETS,
    MODULE_BUCKETS,
    MODULE_ITEM,
    RESERVED_ITEMS,
    RESERVED_RARITY,
    RESET_ITEMS,
    SHARE_COLOURS,
    TICK_CEILING,
    TICK_FLOOR,
    TIER_WEIGHTS,
    TOTAL_LABEL,
    _gacha_tag,
    _module_buckets,
    _share_state,
    include_generic_key,
)


@functools.cache
def _art_paths(res_id):
    """(icon path or "", plate path or None, whether it draws) for one
    item. Fixed for the session: the art ships with the program.

    An item whose art is not in the repo draws its PLATE alone --
    `item_art` gives it an empty icon name, which is not the same as
    an id no table knows, and only the latter draws as text.
    """
    images_dir = Path(__file__).parent.parent.parent / "images"
    art = item_art(res_id)
    icon_path = images_dir / art.icon if art and art.icon else None
    plate = images_dir / RARITY_DIR / art.plate if art and art.plate else None
    drawable = art is not None and (icon_path is None or icon_path.exists())
    return (str(icon_path) if icon_path else "",
            str(plate) if plate and plate.exists() else None, drawable)

# The far-right column carries one icon per row and no words -- no
# heading, no names, no figures. **ONE icon wide, and that is a width
# the tab cannot spare more of**: the three real columns take what
# they need and this gets the remainder, so a second icon here would
# push the four past the window and grid would clip the last icon off
# every row. Widening it means narrowing the icons, or a wider window.
#
# Its rows are `RESERVED_ITEMS` then `MODULE_BUCKETS`, and the two
# together come to as many rows as the tallest column beside it, so
# the block ends level with them rather than short.
RESERVED_ROWS = max(len(spec.names) + 1 + (1 if spec.levelling else 0)
                    for spec in COLUMNS)

# What separates one figure line from the next, and a label from its
# value, inside a figures block. Named because a Text's columns ARE its
# tabs and its lines ARE its newlines -- so these two characters are
# structure rather than punctuation.
LINE_SEP = "\n"
COLUMN_SEP = "\t"

# The stat lines under a row's name. Small, because they are a readout
# under a heading rather than content in their own right.
STAT_FONT = ("Segoe UI", 9)
NAME_FONT = ("Segoe UI", 12, "bold")

# A caption's size in PIXELS, which is what PIL takes where `NAME_FONT`
# states points. 96dpi is what Tk assumes on Windows at 100%; PIL
# knows nothing of `tk scaling`, so the call takes `px`.
CORNER_FONT_PX = round(NAME_FONT[1] * 96 / 72)

# Between the icons of a row, and between one row of icons and the next.
# Levers a rendered distance short of the rule while `ICON_EDGE` reads
# INK: an icon's art stops inside its own box on every side, so part of
# each gap sits inside the icons rather than between them -- and how
# much differs per asset and per axis, so the two are tuned apart.
ICON_GAP_HALF = 0       # spacing: content frame -> content frame -- frame, frame ↔
ROW_GAP = 3             # spacing: content frame -> content frame -- frame, frame ↕

# The heading of a column against the first row under it. The gap runs
# from the heading's BASELINE to the row name's CAPITAL, and three
# things sit in it: five rows of heading box below the baseline, this
# pad, and seven rows of name box above the capital.
#
# **The heading's five cannot be trimmed away.** Two of these three
# titles carry descenders -- `Upgrade` has a `p` and a `g` -- and the
# box below the baseline is what draws them: a `bottom_trim` past
# `HEADING_PAD_BOTTOM` takes the box under the font's linespace and Tk
# clips the glyphs. So the pad goes to its floor and the rest comes off
# the NAME's box instead.
HEADING_GAP = 0         # spacing: panel ↕ unrelated label -- heading, frame ↕

# A row's name against the first figure under it, as `spacing3` on the
# name's line. A lever a rendered distance short of the rule -- the
# name's line box already ends past its own baseline -- and one that
# CANNOT go negative, unlike the padding this replaced: a Text's line
# box is the floor for the gap under it.
NAME_GAP_BELOW = 3      # spacing: label row -> label row -- run, run ↕

# A row's text block against the icons beside it. A lever a rendered
# distance short of the rule: the block's last paint is its widest
# value, and a narrower value on the row being read starts further
# right and leaves the reservation showing.
#
# The icons' box and not their art: every icon carries a transparent
# border so that its art is centred the way the game centres it, and
# the border is part of the icon rather than part of the gap.
TEXT_TO_ICONS = 4       # spacing: label ↔ its element -- label, frame ↔
# What separates a label from its VALUE COLUMN. Both columns are
# RIGHT-ALIGNED tab stops -- the labels end on their colons and the
# values on their last digit -- so this is the whole of the distance
# between the label and the column's left edge, and it is the same on
# every line.
#
# **The column's edge, not the digits.** The column reserves
# `VALUE_DIGITS`, and a value narrower than that starts further right
# and leaves the difference showing -- so a distance measured to the
# digits would read whatever this account's numbers happen to be. A
# rendered distance short of the rule because a colon's ink stops
# inside its own advance.
LABEL_TO_VALUE = 4      # spacing: label ↔ its element -- run, run ↔

# The generic row's checkbox against the icon beside it.
GENERIC_TO_CHECKBOX = 5  # spacing: label ↔ its element -- frame, checkbox ↔

# How wide the figures' column is held, in digits. RESERVED rather than
# fitted: right-aligned values in a column that sizes to its content
# would move the labels beside them every time a figure gained or lost
# a digit, and each row has its own grid, so the blocks would stop
# lining up with each other.
#
# `400%` is the other thing the column has to hold, and a percent sign
# is wider than a digit -- so the reservation is the larger of the two
# rather than the digits alone.
VALUE_DIGITS = 4
VALUE_WIDEST = "400%"
# An EXP row's total counts exp, which runs to five digits. Its extra
# digit comes off the LABEL side where the row's labels leave room, so
# its values stay on the column's right edge with every other row's.
EXP_VALUE_DIGITS = 5

def _tab_floor():
    """The narrowest a Text will draw a TAB, whatever stop follows it.

    **NOT slack, and not removable.** The label column is a
    right-aligned stop with nothing in front of it, so the widest label
    needs this much room before it or Tk abandons the alignment for that
    line alone and starts the words here instead -- which pushes that
    one colon past the column every other label ends on.

    Tk's floor rather than a distance this tab chose: one space of the
    Text's OWN font (`AdjustForTab` in tkTextDisp.c), the figures' face.
    Measured, so it follows the font at every scale.
    """
    return tkfont.Font(font=STAT_FONT).measure(" ")


class MaterialsTab(BaseTab):
    """Upgrade material by class and Element, with its totals."""

    def __init__(self, parent, context):
        super().__init__(parent, context)
        self.material_icons = {}     # res_id -> the Label drawing it
        # (column index, row name) -> (value labels, targets, table, tiers)
        self.material_stats = {}
        # column index -> ({label: [one value Label per item]}, res_ids)
        # for the Advanced row, whose figures are three columns wide
        # and so do not fit `material_stats`.
        self.advanced_stats = {}
        self._column_generics = {}   # column index -> generic res_id
        self.include_generic_vars = {}   # column index -> its BooleanVar
        # The last counts drawn, so the checkbox can redraw the figures
        # without a snapshot being reloaded under it.
        self._quantities = {}
        # Every Delegation Module copy's expiry, every length together.
        # Period items carry no amount -- their copies are listed -- so
        # the counts on the reserved column come from here rather than
        # from the item list.
        self._module_expiries = []
        # One instance for the whole tab, which is how every other tab
        # uses it: the hover state belongs to the pointer, not to a
        # widget.
        self._tooltip = Tooltip(self.colors)
        # Set when a refresh was skipped because another tab was
        # showing; the next time this one is shown, it catches up. See
        # `refresh_materials`.
        self._stale = False
        self.setup_ui()
        # The art is drawn the first time the tab is SHOWN, with the
        # counts it has then: the tab is hidden at startup, and reading
        # and drawing every icon for nobody is most of what building it
        # costs. Until then each label holds a blank of an icon's size,
        # so the layout is already the one the icons will have, and the
        # art is read on a worker so that first draw finds it waiting.
        self._icons_drawn = False
        self._hold_icon_places()
        self._render_stats({})
        preload_art(self._art_to_read())
        self._schedule_expiry_tick()
        self.when_shown(self._on_shown)

    # ------------------------------------------------------------ build

    def setup_ui(self):
        """Setup the Materials tab UI."""
        columns = ttk.Frame(self.frame)
        # spacing: content frame -> content frame -- frame, frame ↔↕
        # spacing: tab list -> first element -- tab, frame ↕
        # A lever short of the rule at both edges, and ASYMMETRIC
        # because the two edges are different things. On the left the
        # block starts with a row's figures, whose widest label is held
        # one `_tab_floor()` in from the block's own edge; on the right
        # it ends with an ICON, whose furthest paint is whichever
        # reaches further -- the artwork, or the bordered box behind its
        # quantity, which `BADGE_MARGIN_RATIO` is what would move.
        columns.pack(fill=tk.BOTH, expand=True, padx=px((3, 2)), pady=px((0, 2)))
        # Content in the EVEN grid columns, an empty expanding one
        # between each pair. Where the tab's leftover width goes is the
        # whole of this arrangement: shared out inside the content
        # cells it lands unequally -- the widest column keeps the least
        # -- and the gaps across the block then run 31, 19 and 5. Given
        # instead to three spacers of one uniform group it lands as
        # three EQUAL gaps, with the block flush against both edges.
        #
        # No widget in a spacer. An empty grid column still takes its
        # share as long as its index falls inside the range the content
        # columns span, and a frame there would show up in every walk
        # of this tab's children.
        for index in range(len(COLUMNS) + 1):
            columns.grid_columnconfigure(2 * index, weight=0)
        for index in range(len(COLUMNS)):
            # spacing: content frame -> content frame -- frame, frame ↔
            # NOT TRACKED: the distance is whatever the tab has spare
            # divided three ways, so it moves with the window. The
            # audit compares against a number; what is fixed here is
            # that the three are equal, which `check_tabs_build` holds.
            columns.grid_columnconfigure(
                2 * index + 1, weight=1, uniform="materials")
        columns.grid_rowconfigure(0, weight=1)

        # One image for every reserved tile on the tab: the art is the
        # same empty plate wherever it appears and carries no count, so
        # there is nothing to draw per tile. Built before the columns
        # because a column's specials row uses it too.
        self._reserved_tile = create_plate_icon(
            str(Path(__file__).parent.parent.parent / "images" / RARITY_DIR
                / rarity_plate(RESERVED_RARITY)),
            background=self.colors["bg"])

        for index, spec in enumerate(COLUMNS):
            column = ttk.Frame(columns)
            column.grid(row=0, column=2 * index, sticky="nsew")
            self._build_column(column, index, spec)

        reserved = ttk.Frame(columns)
        reserved.grid(row=0, column=2 * len(COLUMNS), sticky="nsew")
        self._build_reserved_column(reserved)

    def _build_column(self, column, index, spec):
        """One column: a heading, its rows, its generic, its levelling."""
        sm = self.context.settings_manager
        self.include_generic_vars[index] = tk.BooleanVar(
            value=bool(sm.get(include_generic_key(spec.key), False))
            if sm is not None else False)

        # No `bottom_trim`: see HEADING_GAP. These titles have
        # descenders and the box below the baseline is what draws them.
        make_heading(column, spec.title).pack(anchor=tk.CENTER)

        # `anchor=N` rather than a fill: the rows sit at the top of the
        # column, so its leftover height falls below them rather than
        # being shared out between them.
        rows = ttk.Frame(column)
        rows.pack(anchor=tk.N, pady=px((HEADING_GAP, 0)))

        text_width, label_width = self._text_block_px(spec)

        def add_row(first=False):
            """The next row down, right-anchored.

            **`anchor=E`, not CENTER.** Every row ends in its icons and
            what has to line up is those, so the right edges are what
            the rows are pinned by -- which lets a row needing more
            room than its neighbours take it on the LEFT, where there
            is nothing to disturb. Two rows do: the specials row runs
            an icon wider, and the Advanced row's figures are three
            columns instead of one.
            """
            row = ttk.Frame(rows)
            row.pack(anchor=tk.E, pady=px((0 if first else ROW_GAP, 0)))
            return row

        for position, name in enumerate(spec.names):
            self._build_row(add_row(first=position == 0), index, name,
                            spec.table, spec.tiers, spec.targets,
                            TIER_WEIGHTS, label_width)

        self._column_generics[index] = spec.generic
        self._build_generic_row(add_row(), index, spec, text_width)

        if spec.levelling:
            name, table, group, tiers, targets = spec.levelling
            # `EXP_WEIGHTS`, not `TIER_WEIGHTS`: an EXP material is not
            # three of the tier below it, and the two families spell
            # their tiers alike.
            # A wider value column, taken off the label side as far as
            # the row's own labels allow. See EXP_VALUE_DIGITS.
            value = self._value_column_px(EXP_VALUE_DIGITS)
            extra = value - self._value_column_px()
            stat = tkfont.Font(font=STAT_FONT)
            own = max(stat.measure(word) for word in
                      [TOTAL_LABEL] + [w for w, _cost in targets])
            self._build_row(add_row(), index, group, table, tiers, targets,
                            EXP_WEIGHTS,
                            max(own + _tab_floor(), label_width - extra),
                            label=name, takes_generic=False, value_px=value)

        if spec.advanced:
            self._build_advanced_row(add_row(), index, spec)

        if spec.gacha:
            self._build_gacha_row(add_row(), spec)

    def _build_row(self, row, index, name, table, tiers, targets,
                   weights, label_width, label=None, takes_generic=True,
                   value_px=None):
        """One class, Element or material: its name, figures, icons.

        `weights` prices this row's tiers in bottom-tier equivalents.
        It comes from the caller rather than a lookup here because the
        promotion and EXP families share tier words and disagree about
        what they are worth.

        `takes_generic` says whether the column's checkbox can add its
        stand-in to this row. The generic substitutes for a PROMOTION
        family's bottom tier and buys no exp at all, so the EXP row
        never takes it however the checkbox is set.

        `label` overrides the heading, for a row whose group name
        is not what the user calls it. `value_px` overrides the value
        column's width, for an EXP row.
        """
        # The name, the `Total:` line, then one line per target.
        block = (label_width + px(LABEL_TO_VALUE)
                 + (value_px or self._value_column_px()))
        figures = self._figures_block(
            row, block, 2 + len(targets), (label_width, block),
            ATTRIBUTE_COLORS.get(name, self.colors["fg"]), label or name)
        self.material_stats[(index, label or name)] = (
            figures, targets, table, name, tiers, weights, takes_generic)

        icons = ttk.Frame(row)
        icons.pack(side=tk.LEFT, anchor=tk.N, padx=px((TEXT_TO_ICONS, 0)))
        for position, tier in enumerate(tiers):
            label = self._make_icon_label(icons)
            # Half each side, so two neighbours sum to the rule.
            label.grid(row=0, column=position, padx=px(ICON_GAP_HALF))
            res_id = view.res_id_for(table, name, tier)
            if res_id is not None:
                self.material_icons[res_id] = label

    def _figures_block(self, row, width_px, lines, stops, colour, name):
        """One row's figures as a SINGLE Text, sized to the pixel.

        One Text per row, not a Label per figure. A tab switch re-runs
        the geometry managers over every widget on the page, and nine or
        more labels a row is most of them. The Combatants tab's gear
        cells are built the same way.

        A Text sizes in CHARACTERS and LINES, neither of which is this
        block's width, and its `height` multiplies ONE font's linespace
        where the name line is set in another. So it goes in a frame
        fixed to the pixel with its propagation off, and fills it.

        `stops` are the right edges of the block's columns, in pixels
        from its left: the LABEL column first, then one per value
        column. All right-aligned, which is what puts the colons in a
        line and the digits in another whatever their widths -- and it
        is why every figure line starts with a tab.
        """
        holder = tk.Frame(row, width=width_px,
                          height=self._block_height_px(lines),
                          bg=self.colors["bg"])
        holder.pack_propagate(False)
        holder.pack(side=tk.LEFT, anchor=tk.N)

        text = tk.Text(
            holder, wrap=tk.NONE, bd=0, highlightthickness=px(0),
            padx=px(0), pady=px(0), bg=self.colors["bg"], fg=self.colors["fg"],
            font=STAT_FONT,
            # Selectable but never focusable, and no insertion cursor:
            # the figures can be copied, and nothing about them invites
            # typing.
            takefocus=0, insertwidth=0, cursor="arrow",
            tabs=tuple(x for stop in stops for x in (stop, "right")),
        )
        text.pack(fill=tk.BOTH, expand=True)
        # spacing: label row -> label row -- run, run ↕
        # The gap under the row NAME, which was that label's own bottom
        # padding. `spacing3` is the only lever for it in a Text, and
        # unlike a padding it cannot go negative -- so the name's line
        # box is the floor here rather than something to trim past.
        text.tag_configure("name", font=NAME_FONT, foreground=colour,
                           justify=tk.CENTER, spacing3=px(NAME_GAP_BELOW))
        text.tag_configure("figure", font=STAT_FONT)
        # How far a share has got, on the lines that carry one.
        # See `SHARE_COLOURED`.
        for state, key in SHARE_COLOURS.items():
            text.tag_configure(state, foreground=self.colors[key])
        text.name = name
        return text

    @staticmethod
    def _block_height_px(lines):
        """A figures block's height: its name line, then its figures.

        Measured rather than multiplied by one linespace, the name
        being set in a larger face than the figures under it.
        """
        return (tkfont.Font(font=NAME_FONT).metrics("linespace")
                + px(NAME_GAP_BELOW)
                + (lines - 1) * tkfont.Font(font=STAT_FONT)
                .metrics("linespace"))

    @staticmethod
    def _tag_label(text, label, tag):
        """Put `tag` over one line's LABEL, wherever that line sits.

        Re-applied after every fill: rewriting a Text drops the tags
        with the characters they were on, so a tooltip bound to one
        would stop answering after the first refresh.
        """
        where = text.search(label, "1.0", tk.END)
        if where:
            text.tag_add(tag, where, f"{where}+{len(label)}c")

    @staticmethod
    def _fill_figures(text, rows):
        """Rewrite a block: its name, then one line per figure.

        `rows` is (label, values) per line, the values already
        formatted. Written whole rather than patched line by line --
        a Text has no per-line assignment, and the block is small.

        **Every figure line opens with a tab.** The label column is a
        right-aligned stop like the value columns are, and a stop only
        aligns what follows a tab -- so the label needs one in front of
        it or it starts at the left edge and the colons go ragged.
        """
        text.config(state=tk.NORMAL)
        text.delete("1.0", tk.END)
        text.insert("1.0", text.name, "name")
        for label, values in rows:
            line = LINE_SEP + COLUMN_SEP + COLUMN_SEP.join((label, *values))
            text.insert(tk.END, line, "figure")
            # The VALUES take the share colour, not the label: the
            # label says which target it is and does not move. Each
            # value is coloured on ITS OWN -- the Advanced row carries
            # three, one per item beside it, and none of the three
            # stands in for another, so one verdict over the line would
            # be a verdict over three separate stocks.
            at = text.index("end-1c linestart")
            start = 1 + len(label)
            for value in values:
                state = _share_state(label, value)
                if state:
                    text.tag_add(
                        state,
                        "%s + %d chars" % (at, start),
                        "%s + %d chars" % (at, start + 1 + len(value)))
                start += 1 + len(value)
        text.config(state=tk.DISABLED)

    def _build_advanced_row(self, row, index, spec):
        """The materials that level a node without being a stone.

        Its figures are THREE columns, one per item beside it and in
        the same left-to-right order, because none of the three stands
        in for another -- each reads against its own stock. That makes
        the block wider than any other row's, which is what the rows'
        right-anchoring is for: the extra comes off the LEFT and the
        icons still line up.

        The label column is this row's OWN width rather than the
        column's: its labels are shorter than `+Node 5.1 & 5.2:` above,
        and holding it to that width would push the block wider still
        for no reason.
        """
        stat = tkfont.Font(font=STAT_FONT)
        value_px = self._value_column_px()
        floor = _tab_floor()
        labels = max(stat.measure(word)
                     for word, _costs in ADVANCED_TARGETS) + floor
        # One tab floor between each pair of value columns as well as
        # in front of the labels. A stop exactly a reservation past the
        # one before it leaves no room for the tab that reaches it, so
        # Tk pushes that column right -- and the overshoot ACCUMULATES
        # across the three, taking the last one off the end of a block
        # sized from the stops.
        stops = (labels,) + tuple(
            labels + px(LABEL_TO_VALUE) + value_px
            + n * (value_px + floor)
            for n in range(len(spec.advanced)))
        figures = self._figures_block(
            row, stops[-1], 1 + len(ADVANCED_TARGETS), stops,
            self.colors["fg"], ADVANCED_LABEL)
        self.advanced_stats[index] = (figures, spec.advanced)

        icons = ttk.Frame(row)
        icons.pack(side=tk.LEFT, anchor=tk.N, padx=px((TEXT_TO_ICONS, 0)))
        for position, res_id in enumerate(spec.advanced):
            label = self._make_icon_label(icons)
            label.grid(row=0, column=position, padx=px(ICON_GAP_HALF))
            self.material_icons[res_id] = label

    def _build_gacha_row(self, row, spec):
        """The gacha currencies, and what they come to in PULLS.

        Its figures count something neither item is: a pull costs 160
        of one or 1 of the other, so the block totals what the two buy
        rather than how many are held. That is why it does not go
        through `_build_row`, whose totals are in an item's own units.
        """
        stat = tkfont.Font(font=STAT_FONT)
        labels = max(stat.measure(word)
                     for word, _p, _t in GACHA_TARGETS) + _tab_floor()
        block = labels + px(LABEL_TO_VALUE) + self._value_column_px()
        self.gacha_figures = self._figures_block(
            row, block, 1 + 1 + len(GACHA_TARGETS), (labels, block),
            self.colors["fg"], GACHA_LABEL)

        # A tooltip per LABEL, not per value: the words are what it
        # explains, and a value column reserved four digits wide is
        # mostly empty to hover over. Bound to a TAG rather than a
        # widget, the labels being runs of text inside one Text.
        for word, _pulls, tip in GACHA_TARGETS:
            self.gacha_figures.tag_configure(_gacha_tag(word))
            self._tooltip.bind_tag(self.gacha_figures, _gacha_tag(word), tip)

        icons = ttk.Frame(row)
        icons.pack(side=tk.LEFT, anchor=tk.N, padx=px((TEXT_TO_ICONS, 0)))
        for position, res_id in enumerate(spec.gacha):
            label = self._make_icon_label(icons)
            label.grid(row=0, column=position, padx=px(ICON_GAP_HALF))
            self.material_icons[res_id] = label

    def _build_reserved_column(self, column):
        """The far-right column: one item per row, and no words beside.

        ONE child, not two. Both the spacing audit and
        `check_tabs_build` walk a column as `[heading, rows]` and read
        its title off the first child, so a column with no title stays
        out of their way by having no heading at all rather than by a
        special case in each of them.

        Its rows still line up with the icons beside them, and the
        leading pad is what does it: the height a heading takes plus
        the gap under one, read off a heading built and dropped rather
        than restated here as a number.

        The four MODULE rows all draw the same item and cannot go in
        `material_icons`, which is keyed by res_id -- each shows a
        different slice of the same holding, so they are kept in their
        own list against the window each counts.
        """
        probe = make_heading(column, "")
        top = probe.winfo_reqheight() + px(HEADING_GAP)
        probe.destroy()

        rows = ttk.Frame(column)
        # NOT TRACKED, and not a rule's distance: it is the height of a
        # heading this column does not have, so that its rows land level
        # with the rows beside it. `HEADING_GAP` is the part of it that
        # answers to a rule, and carries the marker.
        # NOT through `px`: `top` is a MEASURED height, and a
        # measurement of a scaled font is already scaled.
        rows.pack(anchor=tk.N, pady=(top, 0))
        self.module_labels = []

        def add(line):
            row = ttk.Frame(rows)
            row.pack(anchor=tk.CENTER, pady=px((0 if line == 0 else ROW_GAP, 0)))
            label = self._make_icon_label(row)
            label.grid(row=0, column=0, padx=px(ICON_GAP_HALF))
            return label

        line = 0
        for res_id in RESERVED_ITEMS:
            label = add(line)
            if res_id is None:
                if self._reserved_tile is not None:
                    label.config(image=self._reserved_tile)
            else:
                self.material_icons[res_id] = label
            line += 1
        for hours, caption in MODULE_BUCKETS:
            self.module_labels.append((add(line), hours, caption))
            line += 1

    def _build_generic_row(self, row, index, spec, text_width):
        """The column's stand-in item, under its last row.

        The icon goes in the LAST icon column, under the bottom
        tier it substitutes for, and the checkbox sits immediately
        left of it. The cells before them are held open by empty
        frames of an icon's width, so the icon lands under that
        tier rather than at the row's left edge.
        """
        # Stands in for the figures block the data rows carry, so this
        # row is as wide as they are and its icon lands under the tier
        # it substitutes for.
        ttk.Frame(row, width=text_width, height=1).pack(
            side=tk.LEFT, anchor=tk.N)

        icons = ttk.Frame(row)
        icons.pack(side=tk.LEFT, anchor=tk.N, padx=px((TEXT_TO_ICONS, 0)))
        last = len(spec.tiers) - 1
        # Every cell the width an ICON's cell takes -- its own width
        # and the pad on both sides. A narrower cell would pull the
        # icon after it left of the tier it stands in for, which is the
        # column it has to sit under; `minsize` is a floor and a
        # checkbox does not reach it on its own.
        for position in range(last + 1):
            icons.grid_columnconfigure(
                # `icon_size` is already scaled; only the gap is not.
                position, minsize=icon_size()[0] + px(2 * ICON_GAP_HALF))
        for position in range(last):
            if position == last - 1:
                # spacing: label ↔ its element -- checkbox, frame ↔
                # Pushed against the icon rather than centred in
                # its own cell, so it reads as belonging to that
                # icon rather than to the row.
                make_checkbox(
                    icons, self.colors, text="Add to totals",
                    variable=self.include_generic_vars[index],
                    command=lambda i=index:
                        self._on_include_generic_toggle(i),
                ).grid(row=0, column=position, sticky="e",
                       padx=px((ICON_GAP_HALF, GENERIC_TO_CHECKBOX)))
                continue
            ttk.Frame(icons, width=icon_size()[0], height=1).grid(
                row=0, column=position, padx=px(ICON_GAP_HALF))

        label = self._make_icon_label(icons)
        label.grid(row=0, column=last, padx=px(ICON_GAP_HALF))
        self.material_icons[spec.generic] = label

    def _make_icon_label(self, parent):
        """A Label carrying nothing of its own around the icon.

        `tk.Label` defaults to a 2px border and a pixel of padding on
        each side, all of it drawn in whatever the widget's background
        is -- which is the pale edge these icons had, and which no
        change to the assets would have removed.
        """
        return tk.Label(parent, bg=self.colors["bg"], fg=self.colors["fg"],
                        bd=0, highlightthickness=px(0), padx=px(0), pady=px(0))

    @staticmethod
    def _text_block_px(spec):
        """(the whole figures block, its label stop) for one column.

        COMPUTED, not measured. Rows are right-anchored, so a block
        of the wrong width moves its row's icons off the tier columns
        above. Measuring the built rows cannot do it: a frame reports a
        requested width of 1 until Tk has processed the geometry, and
        forcing that mid-build means painting a half-built window.

        Both returns are TAB STOPS: the labels end on the first and the
        values on the second, which is the block's own right edge.

        The block is the wider of two things -- the labels, the gap and
        the reserved value column, or the row NAME above them, which
        spans both. Where the name is what widens it, the extra goes to
        the LABEL side, so the two columns stay against the right edge
        with the name centred over them.
        """
        stat = tkfont.Font(font=STAT_FONT)
        name_font = tkfont.Font(font=NAME_FONT)
        figures = [TOTAL_LABEL] + [word for word, _cost in spec.targets]
        names = list(spec.names)
        if spec.levelling:
            label, _table, _group, _tiers, targets = spec.levelling
            figures += [word for word, _cost in targets]
            names.append(label)
        value = MaterialsTab._value_column_px()
        widest_name = max(name_font.measure(word) for word in names)
        label_stop = max(max(stat.measure(word) for word in figures)
                         + _tab_floor(),
                         widest_name - px(LABEL_TO_VALUE) - value)
        return label_stop + px(LABEL_TO_VALUE) + value, label_stop

    @staticmethod
    def _value_column_px(digits=VALUE_DIGITS):
        """The reserved width of the figures' column, in pixels.

        Measured rather than stated: a digit's advance is the font's,
        and the column has to hold `digits` of them. An advance and
        nothing else -- the figures are runs inside a Text, which puts
        no inset of its own around them the way a Label did.
        """
        font = tkfont.Font(font=STAT_FONT)
        return max(font.measure("0" * digits),
                   font.measure(VALUE_WIDEST))

    # ----------------------------------------------------------- update

    def _on_include_generic_toggle(self, index):
        """Remember one column's checkbox and redraw its figures."""
        sm = self.context.settings_manager
        if sm is not None:
            sm.set(include_generic_key(COLUMNS[index].key),
                   bool(self.include_generic_vars[index].get()))
        self._render_stats(self._quantities)

    def refresh_materials(self):
        """Redraw counts and figures from the loaded snapshot.

        Called automatically after data loads -- which, during a
        capture, is after every save. **Skipped while another tab is
        showing**, and caught up when this one is selected: the redraw
        is the costliest part of a live reload, and every Capture Log
        line waits behind that reload.
        """
        if self.is_hidden():
            self._stale = True
            return
        self._stale = False
        if not self.optimizer.raw_data:
            # Nothing captured yet: the art still goes up, at zero.
            if not self._icons_drawn:
                self._render_icons({})
            return
        # Items and currencies together: the three generic materials
        # are currencies, which a snapshot keeps apart from its item
        # list. `item_amounts` is what reads both.
        quantities = item_amounts.held(self.optimizer.raw_data)
        # Period items carry no amount at all -- their copies are
        # LISTED, each with its own expiry -- so they come through
        # `period_items` rather than either source above.
        self._module_expiries = period_items.module_expiries(
            self.optimizer.raw_data.get("inventory", {}))
        self._render_icons(quantities)

    def _on_shown(self):
        """Catch up on a refresh skipped while this tab was hidden, and
        draw the art the first time the tab is shown."""
        if self._stale or not self._icons_drawn:
            self.refresh_materials()

    def _hold_icon_places(self):
        """Give every icon label an icon's size before any art is drawn:
        a blank where `_draw_icon` would put art, the count as text
        where it would put text."""
        self._icon_holder = create_blank_icon(self.colors["bg"])
        labels = [(label, res_id)
                  for res_id, label in self.material_icons.items()]
        labels += [(label, MODULE_ITEM) for label, _h, _c in
                   self.module_labels]
        for label, res_id in labels:
            if _art_paths(res_id)[2]:
                label.config(image=self._icon_holder, text="")
            else:
                label.config(text="0", image="")

    def _art_to_read(self):
        """(icon path, plate path) for every item this tab draws."""
        ids = list(self.material_icons) + [MODULE_ITEM]
        return [_art_paths(r)[:2] for r in ids if _art_paths(r)[2]]

    def _render_icons(self, item_quantities: dict):
        """(Re)draw every icon and every figure beside it.

        `item_quantities` maps res_id -> owned amount; a missing entry
        is 0, which is also how the tab looks before any snapshot is
        loaded.
        """
        self._icons_drawn = True
        self._quantities = item_quantities
        timed = {res_id for res_id, _floor in RESET_ITEMS}
        for res_id, label in self.material_icons.items():
            if res_id not in timed:
                self._draw_icon(label, res_id, item_quantities.get(res_id, 0))
        self._draw_timed_icons()
        self._render_stats(item_quantities)

    def _draw_timed_icons(self):
        """Every icon whose words depend on the clock, at one `now`.

        One reading for all of them: taken per icon, a copy could land
        in two of the module's windows or in none.
        """
        now = time.time()
        counts = _module_buckets(self._module_expiries, now)
        for (label, _hours, caption), held in zip(self.module_labels, counts, strict=True):
            urgent = view.module_colour(caption, held)
            self._draw_icon(label, MODULE_ITEM, held, caption,
                            self.colors[urgent] if urgent else None)

        left = weekly_reset.hours_left(now)
        for res_id, floor in RESET_ITEMS:
            label = self.material_icons.get(res_id)
            if label is None:
                continue
            held = self._quantities.get(res_id, 0)
            caption, colour = view.reset_words(held, floor, left)
            self._draw_icon(label, res_id, held, caption,
                            self.colors[colour] if colour else None)

    def _schedule_expiry_tick(self):
        """Redraw the clock-dependent icons when one would next change.

        Aimed at the countdown's next whole HOUR rather than polled:
        that is the soonest any of these captions changes, and hitting
        it costs one wake an hour. A module copy crossing one of its
        windows is up to `TICK_CEILING` stale, which is the trade named
        in `MODULE_BUCKETS` -- the row it belongs in is the same row
        either way, and only the count moves.
        """
        wait = (weekly_reset.next_reset(time.time()) - time.time()) % 3600
        self.frame.after(int(max(TICK_FLOOR, min(TICK_CEILING, wait)) * 1000),
                         self._on_expiry_tick)

    def _on_expiry_tick(self):
        """Redraw, then aim the next wake."""
        if not self.frame.winfo_exists():
            return
        self._draw_timed_icons()
        self._schedule_expiry_tick()

    def _draw_icon(self, label, res_id, quantity, caption="",
                   caption_fill=None):
        """One item's icon, its count, and any words over its corner.

        Through `item_art` rather than off a table row: the tables
        disagree about what their first fields mean and a row may or
        may not state a rarity, so the art is read by the one accessor
        that knows every shape.

        An item whose art is not in the repo draws its PLATE alone and
        still carries its count -- `item_art` gives it an empty icon
        name, which is not the same as an id no table knows.
        """
        icon_path, plate_path, drawable = _art_paths(res_id)
        photo = (create_icon_with_quantity(
            icon_path, quantity, background=self.colors["bg"],
            plate_path=plate_path, corner_text=caption,
            corner_font_px=px(CORNER_FONT_PX), corner_fill=caption_fill)
            if drawable else None)
        if photo is not None:
            label.config(image=photo, text="")
            label.image = photo       # Tk holds no reference of its own
        else:
            label.config(text=str(quantity), image="")

    def _render_stats(self, item_quantities: dict):
        """The figures under each row's name.

        Every one is derived from that row's own counts. The counts are
        looked up per row rather than accumulated, so a row cannot pick
        up a neighbour's holdings.

        The generic item is the exception, and only on a row that takes
        it and only when the checkbox asks: its stock is shared across
        the column, so adding it to each row counts it once per row
        rather than once. That is what the checkbox is for and why it
        is off by default. The EXP row never takes it -- a Certificate
        raises a ceiling and buys no exp.
        """
        for key, row in self.material_stats.items():
            index, _shown = key
            figures, targets, table, group, tiers, weights, takes = row
            var = self.include_generic_vars.get(index)
            generic = (self._column_generics.get(index)
                       if takes and var is not None and var.get() else None)
            self._fill_figures(figures, view.row_figures(
                item_quantities, targets, table, group, tiers, weights,
                generic))

        if getattr(self, "gacha_figures", None) is not None:
            self._fill_figures(self.gacha_figures,
                               view.gacha_figures(item_quantities))
            for label, _needed, _tip in GACHA_TARGETS:
                self._tag_label(self.gacha_figures, label, _gacha_tag(label))

        for figures, res_ids in self.advanced_stats.values():
            self._fill_figures(figures, view.advanced_figures(
                item_quantities, res_ids))
