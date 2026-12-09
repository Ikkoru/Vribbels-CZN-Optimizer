"""The Materials tab: upgrade material by class and Element, and what
the holdings come to against each target.

Three headed columns -- Combatant promotion, Partner promotion,
potential growth -- and a fourth at the far right carrying one item per
row and no words, the spare width shared evenly between the four. A
data row is a name, its figures, and its three tiers as icons, the
leftmost the most valuable; every row in a column ends in its icons and
is held by its RIGHT edge, so a row needing more room for its figures
takes it on the left and the tiers stand in columns.

**A row's figures come from that row's counts alone** (`views.materials`
says how each kind of row is priced): the promotion rows, each column's
EXP row, the stones column's Advanced row (a value column per item) and
its Gacha Pulls row (a tip on each label). Each column ends in its
GENERIC item, under the bottom tier it stands in for, beside an `Add to
totals` box of its own.

**The reserved column's last four rows all draw the Command Delegation
Module**, each counting the copies expiring inside its window; two of
its items count down to the weekly reset. What depends on the clock is
redrawn on a timer aimed at the countdown's next whole hour.

**A redraw is skipped while the tab is hidden**, and caught up when it
is shown: a capture reloads after every save. The art is read on a
worker at build and drawn the first time the tab is shown; until then
every item's place holds an icon's size, so the layout is already the
one the art will have.

The figures are painted (`FiguresBlock`): a name, then lines whose
labels end on one stop and whose values end on another, as the Tk
tab's Text set them on right-aligned tab stops.
"""

import time

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QCheckBox, QLabel, QWidget

import item_amounts
import period_items
import weekly_reset
from game_data import ATTRIBUTE_COLORS
from views import materials as view
from views.materials import (ADVANCED_LABEL, ADVANCED_TARGETS, COLUMNS,
                             GACHA_LABEL, GACHA_TARGETS, MODULE_BUCKETS,
                             MODULE_ITEM, RESERVED_ITEMS, RESERVED_RARITY,
                             RESET_ITEMS, SHARE_COLOURS, TICK_CEILING,
                             TICK_FLOOR, TOTAL_LABEL, TIER_WEIGHTS,
                             EXP_WEIGHTS, include_generic_key)

from . import item_icons, spacing, theme
from .item_icons import ItemIcon
from .tips import TIPS
from .widgets import TIP_CURSOR, colour

# The row names' face, and the figures' under them: a readout under a
# heading, in the body face.
NAME_FONT = ("Segoe UI", 12, True)
# How wide a value column is held, in digits, or as wide as its widest
# figure where that is wider: reserved rather than fitted, so the
# labels beside a value stay put as its digits come and go.
VALUE_DIGITS = 4
VALUE_WIDEST = "400%"
# An EXP row's total counts exp, which runs to five digits; its extra
# digit comes off the label side where the row's labels leave room.
EXP_VALUE_DIGITS = 5


def _font(spec):
    face, points, bold = spec
    made = QFont(face, points)
    made.setBold(bold)
    return made


def name_font():
    return _font(NAME_FONT)


def stat_font():
    return theme.font("body")


def value_width(digits=VALUE_DIGITS):
    """A value column's reserved width: `digits` digits, or `400%`."""
    metrics = QFontMetrics(stat_font())
    return max(metrics.horizontalAdvance("0" * digits),
               metrics.horizontalAdvance(VALUE_WIDEST))


def _widest(words, font):
    metrics = QFontMetrics(font)
    return max((metrics.horizontalAdvance(w) for w in words), default=0)


def column_stops(spec):
    """(label stop, block width) for a column's promotion rows: the
    labels end on the stop, the values a `CONTROL` past it end on the
    block's right edge. Where the widest row name is wider than that,
    the extra goes to the label side, so the two columns stay at the
    right with the name centred over them."""
    words = [TOTAL_LABEL] + [w for w, _c in spec.targets]
    names = list(spec.names)
    if spec.levelling:
        names.append(spec.levelling[0])
    value = value_width()
    gap = spacing.CONTROL.px
    stop = max(_widest(words, stat_font()),
               _widest(names, name_font()) - gap - value)
    return stop, stop + gap + value


class FiguresBlock(QWidget):
    """One row's name and figures, painted.

    `stops` are the right edges of the block's columns, in pixels from
    its left: the LABEL column first, then one per value column; the
    last is the block's width. Every column is right-aligned, so the
    colons stand in one line and the digits in another. A value on a
    line `views.materials.SHARE_COLOURED` names takes its band's
    colour. `tips` gives a label its tip: underlined, the pointer the
    question arrow over it."""

    def __init__(self, name, tone, stops, lines, parent=None, tips=None):
        super().__init__(parent)
        self.name = name
        self.tone = tone
        self.stops = tuple(stops)
        self.tips = dict(tips or {})
        self.rows = ()
        self.name_font = name_font()
        self.stat_font = stat_font()
        self.tip_font = QFont(self.stat_font)
        self.tip_font.setUnderline(True)
        names = QFontMetrics(self.name_font)
        stats = QFontMetrics(self.stat_font)
        self.name_height = names.height()
        self.line = stats.height()
        self.lines = lines
        width = max(self.stops[-1], names.horizontalAdvance(name))
        self.setFixedSize(width, self.name_height + spacing.ROWS.px
                          + lines * self.line)
        self.setMouseTracking(True)

    def set_rows(self, rows):
        """`rows`, (label, values) per line; repainted only where they
        changed."""
        rows = tuple((label, tuple(values)) for label, values in rows)
        if rows != self.rows:
            self.rows = rows
            self.update()

    def line_top(self, index):
        return self.name_height + spacing.ROWS.px + index * self.line

    def label_rect(self, index):
        """Where line `index`'s label is painted."""
        label = self.rows[index][0]
        font = self.tip_font if label in self.tips else self.stat_font
        width = QFontMetrics(font).horizontalAdvance(label)
        left = self.width() - self.stops[-1]
        return QRect(left + self.stops[0] - width, self.line_top(index),
                     width, self.line)

    def value_rects(self, index):
        """Where each of line `index`'s values is painted."""
        metrics = QFontMetrics(self.stat_font)
        left = self.width() - self.stops[-1]
        out = []
        for stop, value in zip(self.stops[1:], self.rows[index][1],
                               strict=False):
            width = metrics.horizontalAdvance(value)
            out.append(QRect(left + stop - width, self.line_top(index),
                             width, self.line))
        return out

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setFont(self.name_font)
        painter.setPen(colour(self.tone))
        painter.drawText(QRect(0, 0, self.width(), self.name_height),
                         Qt.AlignHCenter | Qt.AlignVCenter, self.name)
        for index, (label, values) in enumerate(self.rows):
            painter.setFont(self.tip_font if label in self.tips
                            else self.stat_font)
            painter.setPen(colour("fg"))
            painter.drawText(self.label_rect(index),
                             Qt.AlignRight | Qt.AlignVCenter, label)
            painter.setFont(self.stat_font)
            for rect, value in zip(self.value_rects(index), values,
                                   strict=False):
                state = view._share_state(label, value)
                painter.setPen(colour(SHARE_COLOURS[state] if state
                                      else "fg"))
                painter.drawText(rect, Qt.AlignRight | Qt.AlignVCenter,
                                 value)
        painter.end()

    def tip_at(self, pos):
        """(label, tip) of the label under `pos`, or (None, "")."""
        for index, (label, _values) in enumerate(self.rows):
            if label in self.tips and self.label_rect(index).contains(pos):
                return label, self.tips[label]
        return None, ""

    def mouseMoveEvent(self, event):
        key, tip = self.tip_at(event.position().toPoint())
        if tip:
            self.setCursor(TIP_CURSOR)
        else:
            self.unsetCursor()
        TIPS.hover(self, tip, key=key)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        TIPS.leave(self)
        super().leaveEvent(event)

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            return True
        return super().event(event)


class MaterialsTab(QWidget):
    """The Materials tab over `core`; `window` the main window, None for
    a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("materials_tab")
        self.core = core
        self.window_ = window
        # res_id -> its place, for every item drawn once.
        self.icons = {}
        # [(place, hours, caption)]: the reserved column's module rows,
        # all one item, each counting its own window.
        self.module_icons = []
        self.reserved_tiles = []
        # (column index, row name) -> (block, targets, table, group,
        # tiers, weights, whether the generic may join its total).
        self.material_stats = {}
        # column index -> (block, res_ids): the Advanced row.
        self.advanced_stats = {}
        self.gacha_figures = None
        self.generics = {}
        self.include_generic = {}
        # column index -> its rows' widgets, top to bottom.
        self.rows = {}
        self.quantities = {}
        self.module_expiries = []
        self.drawn = False
        self.stale = False
        self.draws = 0
        self._build()
        self._render_stats({})
        item_icons.preload(list(self.icons) + [MODULE_ITEM],
                           self.devicePixelRatioF())
        self._tick = QTimer(self)
        self._tick.setSingleShot(True)
        self._tick.timeout.connect(self._on_tick)
        self._aim_tick()
        if window is not None and hasattr(window, "data_loaded"):
            window.data_loaded.connect(self.refresh_materials)

    # ------------------------------------------------------------ context

    @property
    def optimizer(self):
        return self.core.optimizer

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    # ------------------------------------------------------------ layout

    def _build(self):
        row = spacing.hbox(self, spacing.GROUP, spacing.EDGE)
        for index, spec in enumerate(COLUMNS):
            if index:
                # The spare width shared evenly between the columns.
                row.addStretch(1)
            row.addWidget(self._column(index, spec), 0, Qt.AlignTop)
        row.addStretch(1)
        row.addWidget(self._reserved_column(), 0, Qt.AlignTop)

    def _column(self, index, spec):
        """One column: a heading, its rows, its generic, its EXP row,
        and in the stones column the Advanced and Gacha Pulls rows."""
        column = QWidget(self)
        column.setObjectName(f"materials_{spec.key}")
        layout = spacing.vbox(column, spacing.BLOCK)
        heading = QLabel(spec.title, column)
        heading.setObjectName(f"materials_heading_{spec.key}")
        heading.setFont(theme.font("heading"))
        layout.addWidget(heading, 0, Qt.AlignHCenter)
        rows = spacing.vbox(None, spacing.ROWS)
        layout.addLayout(rows)
        layout.addStretch(1)
        self.rows[index] = []
        stop, width = column_stops(spec)
        value = value_width()
        gap = spacing.CONTROL.px

        def add(widget):
            rows.addWidget(widget, 0, Qt.AlignRight)
            self.rows[index].append(widget)

        for name in spec.names:
            add(self._row(column, index, name, spec.table, spec.tiers,
                          spec.targets, TIER_WEIGHTS, (stop, width)))
        self.generics[index] = spec.generic
        add(self._generic_row(column, index, spec))
        if spec.levelling:
            label, table, group, tiers, targets = spec.levelling
            wide = value_width(EXP_VALUE_DIGITS)
            own = _widest([TOTAL_LABEL] + [w for w, _c in targets],
                          stat_font())
            lstop = max(own, stop - (wide - value),
                        _widest([label], name_font()) - gap - wide)
            add(self._row(column, index, group, table, tiers, targets,
                          EXP_WEIGHTS, (lstop, lstop + gap + wide),
                          label=label, takes_generic=False))
        if spec.advanced:
            add(self._advanced_row(column, index, spec))
        if spec.gacha:
            add(self._gacha_row(column, spec))
        return column

    def _row_widget(self, parent, name):
        widget = QWidget(parent)
        widget.setObjectName(name)
        return widget, spacing.hbox(widget, spacing.CONTROL)

    def _icons(self, parent, res_ids):
        """Items side by side, flush: (layout, [places])."""
        layout = spacing.hbox(None, spacing.NONE)
        places = []
        for res_id in res_ids:
            place = ItemIcon(parent)
            layout.addWidget(place, 0, Qt.AlignTop)
            places.append(place)
            if res_id is not None:
                self.icons[res_id] = place
        return layout, places

    def _row(self, parent, index, group, table, tiers, targets, weights,
             stops, label=None, takes_generic=True):
        """One class, Element or material: its name, figures, icons.
        `weights` prices its tiers; `takes_generic` whether the
        column's `Add to totals` may add the generic to it (never the
        EXP row: a Certificate buys no exp)."""
        shown = label or group
        widget, layout = self._row_widget(parent,
                                          f"materials_row_{index}_{shown}")
        block = FiguresBlock(shown, ATTRIBUTE_COLORS.get(group, "fg"),
                             stops, 1 + len(targets), widget)
        layout.addWidget(block, 0, Qt.AlignTop)
        ids = [view.res_id_for(table, group, tier) for tier in tiers]
        icons, places = self._icons(widget, ids)
        layout.addLayout(icons)
        widget.places = places
        self.material_stats[(index, shown)] = (
            block, targets, table, group, tiers, weights, takes_generic)
        return widget

    def _advanced_row(self, parent, index, spec):
        """The materials that level a node without being a stone: a
        value column per item, in the items' order, each read against
        its own stock."""
        widget, layout = self._row_widget(parent,
                                          f"materials_row_{index}_advanced")
        labels = _widest([w for w, _c in ADVANCED_TARGETS], stat_font())
        value = value_width()
        first = labels + spacing.CONTROL.px + value
        stops = (labels,) + tuple(first + n * (value + spacing.SET.px)
                                  for n in range(len(spec.advanced)))
        block = FiguresBlock(ADVANCED_LABEL, "fg", stops,
                             len(ADVANCED_TARGETS), widget)
        layout.addWidget(block, 0, Qt.AlignTop)
        icons, places = self._icons(widget, spec.advanced)
        layout.addLayout(icons)
        widget.places = places
        self.advanced_stats[index] = (block, spec.advanced)
        return widget

    def _gacha_row(self, parent, spec):
        """The gacha currencies, and what they come to in PULLS; each
        label carries what it assumes as its tip."""
        widget, layout = self._row_widget(parent, "materials_row_gacha")
        tips = {word: tip for word, _pulls, tip in GACHA_TARGETS}
        labels = _widest([TOTAL_LABEL, *tips], stat_font())
        block = labels + spacing.CONTROL.px + value_width()
        self.gacha_figures = FiguresBlock(
            GACHA_LABEL, "fg", (labels, block), 1 + len(GACHA_TARGETS),
            widget, tips=tips)
        layout.addWidget(self.gacha_figures, 0, Qt.AlignTop)
        icons, places = self._icons(widget, spec.gacha)
        layout.addLayout(icons)
        widget.places = places
        return widget

    def _generic_row(self, parent, index, spec):
        """The column's stand-in item under the bottom tier it stands in
        for, its `Add to totals` box beside it."""
        widget, layout = self._row_widget(parent,
                                          f"materials_row_{index}_generic")
        box = QCheckBox("Add to totals", widget)
        box.setObjectName(f"materials_generic_{spec.key}")
        sm = self.settings_manager
        box.setChecked(bool(sm.get(include_generic_key(spec.key), False))
                       if sm is not None else False)
        box.toggled.connect(lambda on, i=index: self._generic_toggled(i, on))
        self.include_generic[index] = box
        layout.addWidget(box, 0, Qt.AlignVCenter)
        icons, places = self._icons(widget, (spec.generic,))
        layout.addLayout(icons)
        widget.places = places
        return widget

    def _reserved_column(self):
        """The far-right column: one item per row and no words. Its
        heading is a blank line in the headings' face, so its rows
        stand level with the rows beside it."""
        column = QWidget(self)
        column.setObjectName("materials_reserved")
        layout = spacing.vbox(column, spacing.BLOCK)
        blank = QLabel(" ", column)
        blank.setFont(theme.font("heading"))
        layout.addWidget(blank)
        rows = spacing.vbox(None, spacing.ROWS)
        layout.addLayout(rows)
        layout.addStretch(1)
        for res_id in RESERVED_ITEMS:
            place = ItemIcon(column)
            rows.addWidget(place, 0, Qt.AlignHCenter)
            if res_id is None:
                self.reserved_tiles.append(place)
            else:
                self.icons[res_id] = place
        for hours, caption in MODULE_BUCKETS:
            place = ItemIcon(column)
            rows.addWidget(place, 0, Qt.AlignHCenter)
            self.module_icons.append((place, hours, caption))
        return column

    # ------------------------------------------------------------ refresh

    def _generic_toggled(self, index, on):
        sm = self.settings_manager
        if sm is not None:
            sm.set(include_generic_key(COLUMNS[index].key), bool(on))
        self._render_stats(self.quantities)

    def refresh_materials(self, *_args):
        """Counts and figures from the loaded snapshot. Skipped while
        the tab is hidden, and caught up when it is shown
        (`showEvent`)."""
        if not self.isVisible():
            self.stale = True
            return
        self.stale = False
        raw = getattr(self.optimizer, "raw_data", None)
        if not raw:
            # Nothing captured yet: the art still goes up, at zero.
            if not self.drawn:
                self.render_icons({})
            return
        # Items and currencies together: the generic materials are
        # currencies, which a snapshot keeps apart from its items.
        quantities = item_amounts.held(raw)
        # Period items carry no amount: their copies are listed.
        self.module_expiries = period_items.module_expiries(
            raw.get("inventory", {}))
        self.render_icons(quantities)

    def showEvent(self, event):
        super().showEvent(event)
        if self.stale or not self.drawn:
            self.refresh_materials()

    def event(self, event):
        # Art is drawn for one device pixel ratio: a move to a monitor
        # of another scale draws it again.
        if event.type() == QEvent.DevicePixelRatioChange and self.drawn:
            self.render_icons(self.quantities)
        return super().event(event)

    def render_icons(self, quantities):
        """Every icon and every figure beside it, from `quantities`
        (res_id -> held; a missing one is 0)."""
        self.drawn = True
        self.draws += 1
        self.quantities = quantities
        ratio = self.devicePixelRatioF()
        timed = {res_id for res_id, _floor in RESET_ITEMS}
        for res_id, place in self.icons.items():
            if res_id not in timed:
                held = quantities.get(res_id, 0)
                place.show_art(item_icons.icon_pixmap(res_id, held, ratio),
                               held)
        tile = item_icons.plate_pixmap(RESERVED_RARITY, ratio)
        for place in self.reserved_tiles:
            place.show_art(tile, "")
        self._draw_timed()
        self._render_stats(quantities)

    def _draw_timed(self):
        """Every icon whose words depend on the clock, at one `now`: per
        icon, a copy could land in two of the module's windows or in
        none."""
        now = time.time()
        ratio = self.devicePixelRatioF()
        counts = view._module_buckets(self.module_expiries, now)
        for (place, _hours, caption), held in zip(self.module_icons, counts,
                                                  strict=True):
            place.show_art(item_icons.icon_pixmap(
                MODULE_ITEM, held, ratio, caption,
                view.module_colour(caption, held)), held)
        left = weekly_reset.hours_left(now)
        for res_id, floor in RESET_ITEMS:
            place = self.icons.get(res_id)
            if place is None:
                continue
            held = self.quantities.get(res_id, 0)
            caption, tone = view.reset_words(held, floor, left)
            place.show_art(item_icons.icon_pixmap(res_id, held, ratio,
                                                  caption, tone), held)

    def _aim_tick(self):
        """Wake when a clock-dependent caption could next change: the
        countdown's next whole hour, within `TICK_FLOOR` and
        `TICK_CEILING`."""
        now = time.time()
        wait = (weekly_reset.next_reset(now) - now) % 3600
        self._tick.start(int(max(TICK_FLOOR, min(TICK_CEILING, wait))
                             * 1000))

    def _on_tick(self):
        if self.drawn and self.isVisible():
            self._draw_timed()
        self._aim_tick()

    def _render_stats(self, quantities):
        """Every row's figures, each from its own counts; the generic
        joins a row only where it may and its column's box is ticked."""
        for (index, _shown), row in self.material_stats.items():
            block, targets, table, group, tiers, weights, takes = row
            box = self.include_generic.get(index)
            generic = (self.generics.get(index)
                       if takes and box is not None and box.isChecked()
                       else None)
            block.set_rows(view.row_figures(quantities, targets, table,
                                            group, tiers, weights, generic))
        if self.gacha_figures is not None:
            self.gacha_figures.set_rows(view.gacha_figures(quantities))
        for block, res_ids in self.advanced_stats.values():
            block.set_rows(view.advanced_figures(quantities, res_ids))

    def sizeHint(self):
        return QSize(super().sizeHint())
