"""The Optimizer tab's parts, each a widget that shows what it is given
and says what the user changed: no settings, no optimizer. The tab
(`optimizer_tab.py`) wires them to both; the mockups fill them with
canned rows. Which part sits where is the arrangement's
(`optimizer_layouts.py`).

What each says: `edited(key, value)` for a per-combatant setting, keyed
as the settings file keys it; the panels with buttons have their own
signals. Filling a panel from the settings (`load`) says nothing.
"""

from typing import ClassVar

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QListView, QListWidget, QListWidgetItem,
                               QMenu, QPushButton, QSizePolicy, QStyle,
                               QWidget)

from views import optimizer as view
from views.optimizer import OWN_FRAGMENT_TAG

from game_data import RARITY_COLORS

from . import spacing
from .widgets import (ClickLabel, LevelSpin, Panel, RowsTable, StepSlider,
                      TenthSpin, label, paint_text, set_tip, spin, struck)


def _blocked(*widgets):
    """Signal blockers for `widgets`, held while a panel is filled."""
    return [QSignalBlocker(w) for w in widgets]


# ------------------------------------------------------------ the run bar

class CombatantBlock(QWidget):
    """The combatant picker and the level stepper, each under its
    caption as in the Tk tab, and the preset line under both. What
    `beside_fields` is given (Start and Stop) sits on the fields' row."""

    picked = Signal(str)
    level_edited = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("combatant_block")
        column = spacing.vbox(self, spacing.ROWS)
        # A caption and the field under it are one control, flush: the
        # caption's line box already leaves room under its text.
        self.fields = spacing.grid(None, spacing.GROUP, spacing.NONE)
        self.fields.addWidget(label("Combatant:", self), 0, 0)
        self.combo = QComboBox(self)
        self.combo.setObjectName("combatant")
        # As wide as the longest name with the list's scroll bar beside.
        self.combo.setMinimumContentsLength(12)
        self.combo.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMaxVisibleItems(25)
        self.combo.textActivated.connect(self.picked.emit)
        self.fields.addWidget(self.combo, 1, 0)
        caption = label("Optimize for LVL:", self)
        set_tip(caption, view.LEVEL_TOOLTIP)
        self.fields.addWidget(caption, 0, 1)
        self.level = LevelSpin(view.LEVEL_CHOICES, view.snap_level, self)
        self.level.setObjectName("level")
        self.level.valueChanged.connect(
            lambda _v: self.level_edited.emit(
                view.level_setting(self.level.text_value())))
        self.fields.addWidget(self.level, 1, 1, Qt.AlignLeft)
        self.fields.setColumnStretch(3, 1)
        column.addLayout(self.fields)
        self.preset = label(view.preset_text(None), self, tone="fg_dim")
        column.addWidget(self.preset)

    def beside_fields(self, widget):
        """`widget` on the fields' row, after the level stepper."""
        widget.setParent(self)
        self.fields.addWidget(widget, 1, 2, Qt.AlignLeft | Qt.AlignVCenter)

    def set_names(self, names, current):
        with_blocked = _blocked(self.combo)
        if [self.combo.itemText(i) for i in range(self.combo.count())] \
                != list(names):
            self.combo.clear()
            self.combo.addItems(list(names))
        self.combo.setCurrentIndex(self.combo.findText(current)
                                   if current else -1)
        del with_blocked

    def names(self):
        return [self.combo.itemText(i) for i in range(self.combo.count())]

    def set_level(self, stored):
        with_blocked = _blocked(self.level)
        self.level.set_text_value(view.level_text(stored))
        del with_blocked


class RunButtons(QWidget):
    """Start and Stop."""

    def __init__(self, parent=None):
        super().__init__(parent)
        row = spacing.hbox(self, spacing.SET)
        self.start = QPushButton("Start", self)
        self.start.setObjectName("start")
        self.stop = QPushButton("Stop", self)
        self.stop.setObjectName("stop")
        row.addWidget(self.start)
        row.addWidget(self.stop)


class FiltersBlock(QWidget):
    """What is loaded, and the two filters every combatant's run takes:
    the least MF level, and off-Element Slot V mains."""

    min_level_edited = Signal(int)
    offelement_edited = Signal(bool)

    def __init__(self, parent=None, *, align=Qt.AlignRight):
        super().__init__(parent)
        column = spacing.vbox(self, spacing.ROWS)
        self.status = label(view.NO_DATA_TEXT, self, tone="fg_dim")
        column.addWidget(self.status, 0, align)
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(label(view.MIN_LEVEL_LABEL, self))
        self.min_level = spin(0, 5, self, value=4)
        self.min_level.setObjectName("min_level")
        self.min_level.valueChanged.connect(self.min_level_edited.emit)
        row.addWidget(self.min_level)
        column.addLayout(row)
        self.offelement = QCheckBox(view.OFFELEMENT_LABEL, self)
        self.offelement.setObjectName("offelement")
        self.offelement.setLayoutDirection(Qt.RightToLeft)
        set_tip(self.offelement, view.OFFELEMENT_TOOLTIP)
        self.offelement.toggled.connect(self.offelement_edited.emit)
        column.addWidget(self.offelement, 0, align)
        column.setAlignment(row, align)

    def set_loaded(self, count):
        if count:
            self.status.setText(view.loaded_text(count))
            paint_text(self.status, "green")
        else:
            self.status.setText(view.NO_DATA_TEXT)
            paint_text(self.status, "fg_dim")

    def load(self, min_level, offelement):
        with_blocked = _blocked(self.min_level, self.offelement)
        self.min_level.setValue(int(min_level))
        self.offelement.setChecked(bool(offelement))
        del with_blocked


def help_text(parent=None):
    """The tab's few lines on what it does and how to keep a run short."""
    made = label(view.HELP_TEXT, parent, tone="fg_dim", wrap=True)
    made.setObjectName("help")
    return made


# ------------------------------------------------------- Stats Comparison

class StatsPanel(Panel):
    """The selected combatant's stats now and with the picked build.
    A right click offers each build's stat contributions."""

    breakdown = Signal(bool)

    SAMPLES: ClassVar[dict] = {
        "stat": "Pot7 Extra%" + view.COND_MARK, "current": "99999",
        "new": "99999", "diff": "+9999"}

    def __init__(self, parent=None):
        super().__init__("Stats Comparison", parent, framed=False,
                         name="stats_panel")
        rows = len(view.STATS_COMPARE_ROWS)
        self.table = RowsTable(view.STATS_COLUMNS, self,
                               samples=self.SAMPLES, rows_shown=rows,
                               tags={"pos": "green", "neg": "red",
                                     "header": "fg_dim"},
                               name="stats")
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        self.body.addWidget(self.table)
        self.body.addStretch(1)
        self.menu_enabled = True

    def _menu(self, point):
        if not self.menu_enabled:
            return
        menu = self.context_menu()
        menu.exec(self.table.viewport().mapToGlobal(point))

    def context_menu(self):
        menu = QMenu(self)
        menu.addAction("Show all stat contributions (selected build)",
                       lambda: self.breakdown.emit(True))
        menu.addAction("Show all stat contributions (currently equipped)",
                       lambda: self.breakdown.emit(False))
        return menu


# ------------------------------------------------------ Important Settings

def _slider_row(grid, row, parent, name, slider_name):
    """A name, a slider and its readout, in `row` of `grid`."""
    if name is not None:
        grid.addWidget(label(name, parent), row, 0)
    slider = StepSlider(parent)
    slider.setObjectName(slider_name)
    readout = label("0%", parent)
    readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    readout.setMinimumWidth(readout.fontMetrics().horizontalAdvance("100%"))
    slider.valueChanged.connect(lambda v: readout.setText(f"{v}%"))
    return slider, readout


class ImportantPanel(Panel):
    """How the combatant fights: what its damage is, what it scales off,
    what Shielding & Healing are worth, and mains forced on a slot."""

    edited = Signal(str, object)
    force_edited = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__("Important Settings", parent, name="important",
                         body_spacing=spacing.UNRELATED)
        self.sliders = {}
        self.readouts = {}

        block = spacing.vbox(None, spacing.ROWS)
        # "Fracture/Scorched" is one choice: Qt may break a line after a
        # slash, and a word joiner (U+2060) forbids that break there.
        block.addWidget(label(view.DMG_CAPTION.replace("/", "/" + chr(0x2060)),
                              self, wrap=True))
        grid = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        for index, (key, name) in enumerate(view.DMG_SLIDERS):
            slider, readout = _slider_row(grid, index, self, name, key)
            grid.addWidget(slider, index, 1)
            grid.addWidget(readout, index, 2)
            self._wire(key, slider, readout)
        grid.setColumnStretch(1, 1)
        block.addLayout(grid)
        self.body.addLayout(block)

        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(label(view.AD_CAPTION, self, wrap=True))
        grid = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        slider, readout = _slider_row(grid, 0, self, "ATK", "atk_def_split")
        grid.addWidget(slider, 0, 1)
        grid.addWidget(label("DEF", self), 0, 2)
        grid.addWidget(readout, 0, 3)
        grid.setColumnStretch(1, 1)
        self._wire("atk_def_split", slider, readout)
        block.addLayout(grid)
        self.body.addLayout(block)

        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(label(view.SH_CAPTION, self, wrap=True))
        grid = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        slider, readout = _slider_row(grid, 0, self, None,
                                      "shielding_healing_weight")
        grid.addWidget(slider, 0, 0)
        grid.addWidget(readout, 0, 1)
        grid.setColumnStretch(0, 1)
        self._wire("shielding_healing_weight", slider, readout)
        block.addLayout(grid)
        self.body.addLayout(block)

        row = spacing.hbox(None, spacing.GROUP)
        row.addWidget(label(view.FORCE_CAPTION, self))
        boxes = spacing.hbox(None, spacing.SET)
        self.force = {}
        for key, text, _slot, _stat in view.FORCE_MAIN_DEFS:
            box = QCheckBox(text, self)
            box.setObjectName(key)
            box.toggled.connect(
                lambda on, k=key: self.force_edited.emit(k, on))
            boxes.addWidget(box)
            self.force[key] = box
        row.addLayout(boxes)
        row.addStretch(1)
        self.body.addLayout(row)
        self.body.addStretch(1)

    def _wire(self, key, slider, readout):
        self.sliders[key] = slider
        self.readouts[key] = readout
        slider.valueChanged.connect(lambda v, k=key: self.edited.emit(k, v))

    def load(self, settings):
        widgets = [*self.sliders.values(), *self.force.values()]
        with_blocked = _blocked(*widgets)
        for key, slider in self.sliders.items():
            value = int(settings.get(key, 0) or 0)
            slider.setValue(value)
            self.readouts[key].setText(f"{value}%")
        force = settings.get("force_main", {}) or {}
        for key, box in self.force.items():
            box.setChecked(bool(force.get(key, False)))
        del with_blocked


# ---------------------------------------------------------- Have at Least

class HavePanel(Panel):
    """The least of each stat a build must reach, and the Potential 7
    fill."""

    edited = Signal(str, object)
    fill = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(view.HAL_TITLE, parent, name="have",
                         body_spacing=spacing.BLOCK)
        self.fields = {}
        columns = spacing.hbox(None, spacing.GROUP)
        for index, stats in enumerate(view.HAL_COLUMNS):
            if index:
                columns.addStretch(1)
            grid = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
            for row, stat in enumerate(stats):
                grid.addWidget(label(view.DISPLAY_NAMES.get(stat, stat),
                                     self), row, 0)
                lo, hi = view.hal_range(stat)
                if stat in view.HAL_STATS_WITH_PCT:
                    field = TenthSpin(self, top=hi)
                    field.valueChanged.connect(
                        lambda v, s=stat: self.edited.emit(s, round(v, 1)))
                else:
                    field = spin(lo, hi, self)
                    field.valueChanged.connect(
                        lambda v, s=stat: self.edited.emit(s, int(v)))
                field.setObjectName(f"hal_{stat}")
                field.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                grid.addWidget(field, row, 1)
                self.fields[stat] = field
            # The rows at the top, a short column's slack under them.
            grid.setRowStretch(len(stats), 1)
            columns.addLayout(grid)
        self.body.addLayout(columns)
        self.body.addWidget(label(view.HAL_NOTE, self, tone="fg_dim",
                                  wrap=True))
        self.body.addStretch(1)
        self.caption = label(view.P7_FILL_CAPTION, self)
        self.body.addWidget(self.caption)
        buttons = spacing.hbox(None, spacing.SET)
        self.p7_buttons = {}
        for key, text, tip in (("minimum", "Minimum",
                                view.P7_MINIMUM_TOOLTIP),
                               ("full", "Full Effect", view.P7_FULL_TOOLTIP)):
            button = QPushButton(text, self)
            button.setObjectName(f"p7_{key}")
            set_tip(button, tip)
            button.setEnabled(False)
            button.clicked.connect(
                lambda _c=False, full=key == "full": self.fill.emit(full))
            buttons.addWidget(button)
            self.p7_buttons[key] = button
        buttons.addStretch(1)
        self.body.addLayout(buttons)
        self._plain_font = QFont(self.font())

    def load(self, minimums):
        with_blocked = _blocked(*self.fields.values())
        for stat, field in self.fields.items():
            raw = minimums.get(stat, 0) or 0
            field.setValue(round(float(raw), 1)
                           if stat in view.HAL_STATS_WITH_PCT else int(raw))
        del with_blocked

    def set_values(self, values):
        """Set the fields of `values`, as a user would: each says so."""
        for stat, value in values.items():
            self.fields[stat].setValue(value)

    def set_p7(self, pressable, priced):
        """The fill buttons pressable or not, and struck through with
        the caption's ` Auto` where the score prices it already."""
        self.caption.setText(view.P7_FILL_CAPTION
                             + (view.P7_AUTO_SUFFIX if priced else ""))
        for button in self.p7_buttons.values():
            button.setEnabled(pressable)
            button.setFont(struck(self._plain_font) if priced
                           else self._plain_font)


# ------------------------------------------------------ Set Configuration

class SetsPanel(Panel):
    """Max Flex Slots, the damage averages, and the sets to try, a
    conditional one with the share of damage its effect helps."""

    edited = Signal(str, object)
    sets_edited = Signal(list)
    shares_edited = Signal(dict)

    def __init__(self, parent=None):
        super().__init__("Set Configuration", parent, name="sets")
        row = spacing.hbox(None, spacing.GROUP)
        pair = spacing.hbox(None, spacing.CONTROL)
        pair.addWidget(label("Max Flex Slots", self))
        self.flex = spin(0, 6, self, value=4)
        self.flex.setObjectName("max_flex_slots")
        self.flex.valueChanged.connect(
            lambda v: self.edited.emit("max_flex_slots", int(v)))
        pair.addWidget(self.flex)
        row.addLayout(pair)
        row.addStretch(1)
        self.averages = {}
        for text, key, default in view.AVG_FIELDS:
            pair = spacing.hbox(None, spacing.CONTROL)
            pair.addWidget(label(text, self))
            field = spin(-9999, 9999, self, value=default)
            field.setObjectName(key)
            field.valueChanged.connect(
                lambda v, k=key: self.edited.emit(k, int(v)))
            pair.addWidget(field)
            row.addLayout(pair)
            self.averages[key] = field
        self.body.addLayout(row)
        self.body.addWidget(label(view.SETS_NOTE, self, wrap=True))

        self.boxes, self.shares = {}, {}
        grid = spacing.grid(None, spacing.GROUP, spacing.ROWS)
        grid.setObjectName("set_grid")
        rows = view.set_rows()
        four = [r for r in rows if r["pieces"] == 4]
        two = [r for r in rows if r["pieces"] != 4]
        columns = 3
        at = 0
        for group in (four, two):
            if at:
                # The 2-piece sets start on a row of their own.
                at = -(-at // columns) * columns
            for entry in group:
                grid.addLayout(self._set_cell(entry), at // columns,
                               at % columns)
                at += 1
        for column in range(columns):
            grid.setColumnStretch(column, 0)
        grid.setColumnStretch(columns, 1)
        self.body.addLayout(grid)
        self.body.addStretch(1)

    def _set_cell(self, entry):
        cell = spacing.hbox(None, spacing.CONTROL)
        box = QCheckBox(entry["count"], self)
        box.setObjectName(f"set_{entry['id']}")
        if entry["count_colour"]:
            paint_text(box, entry["count_colour"])
        box.toggled.connect(self._sets_changed)
        name = ClickLabel(entry["name"], self)
        if entry["name_colour"]:
            paint_text(name, entry["name_colour"])
        set_tip(name, entry["tooltip"])
        name.clicked.connect(box.toggle)
        cell.addWidget(box)
        cell.addWidget(name)
        if entry["conditional"]:
            share = spin(0, 100, self, value=0)
            share.setObjectName(f"share_{entry['id']}")
            share.valueChanged.connect(self._shares_changed)
            cell.addWidget(share)
            self.shares[entry["id"]] = share
        cell.addStretch(1)
        self.boxes[entry["id"]] = box
        return cell

    def selected(self):
        return [sid for sid, box in self.boxes.items() if box.isChecked()]

    def share_values(self):
        """{set id: share} for every conditional set, zeros included."""
        return {sid: field.value() for sid, field in self.shares.items()}

    def _sets_changed(self, _on=None):
        self.sets_edited.emit(self.selected())

    def _shares_changed(self, _value=None):
        self.shares_edited.emit({str(sid): v for sid, v
                                 in self.share_values().items() if v > 0})

    def load(self, settings):
        widgets = [self.flex, *self.averages.values(),
                   *self.boxes.values(), *self.shares.values()]
        with_blocked = _blocked(*widgets)
        self.flex.setValue(int(settings.get("max_flex_slots", 6)))
        for _text, key, default in view.AVG_FIELDS:
            self.averages[key].setValue(int(settings.get(key, default)))
        chosen = set(settings.get("sets_selected", []))
        for sid, box in self.boxes.items():
            box.setChecked(sid in chosen)
        shares = settings.get("set_effect_pcts", {}) or {}
        for sid, field in self.shares.items():
            try:
                field.setValue(int(shares.get(str(sid), 0)))
            except (TypeError, ValueError):
                field.setValue(0)
        del with_blocked


class ElementPanel(Panel):
    """The Element an Unknown-attribute combatant's damage is read as.
    Shown only for such a combatant."""

    edited = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(view.ELEMENT_OVERRIDE_TITLE, parent,
                         name="element_override")
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(label(view.ELEMENT_OVERRIDE_CAPTION, self))
        self.combo = QComboBox(self)
        self.combo.addItems(view.ELEMENT_CHOICES)
        self.combo.textActivated.connect(
            lambda text: self.edited.emit("element_override", text or None))
        row.addWidget(self.combo)
        row.addStretch(1)
        self.body.addLayout(row)
        self.body.addStretch(1)

    def load(self, value):
        with_blocked = _blocked(self.combo)
        self.combo.setCurrentText(value or "")
        del with_blocked


# -------------------------------------------------- Exclude Combatant's MFs

# How far a list item draws its words above a label's in the same font,
# in logical pixels: `FlowList._inset` lifts the names by it less.
ITEM_TEXT_RISE = 1


class FlowList(QListWidget):
    """Names in rows as wide as the list, as many to a row as fit, the
    list as tall as its rows. Checkable names, or in Order Mode names
    dragged to reorder.

    The list gives its height for a width (`heightForWidth`), so the
    layout's first pass already makes it as tall as its rows: fitted
    once shown, the panel was drawn tall for a frame, then closed up."""

    reordered = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("exclude_list")
        self.setViewMode(QListView.ListMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setUniformItemSizes(False)
        self.setSpacing(spacing.SET.px // 2)
        self.setFrameShape(QListWidget.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setFocusPolicy(Qt.NoFocus)
        self.viewport().setAutoFillBackground(False)
        # Preferred, not Fixed: a Fixed height is capped at `sizeHint`,
        # which knows no width, under the height for the width.
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._inset()
        self.model().rowsMoved.connect(self._moved)
        for change in (self.model().rowsInserted, self.model().rowsRemoved,
                       self.model().modelReset):
            change.connect(self._refit)

    def _inset(self):
        """The first name's checkbox, or its words in Order Mode, at the
        list's left edge, and its words where a label's would stand at
        the list's top. The view places names `spacing()` in from its
        corner, and the style draws each `PM_FocusFrameHMargin + 1` in
        from its own edge; an item draws its words `ITEM_TEXT_RISE`
        above a label's. The viewport is moved by the difference, past
        the list's edges, which clip it; the gaps between names stay."""
        margin = self.style().pixelMetric(QStyle.PM_FocusFrameHMargin,
                                          None, self) + 1
        self.setViewportMargins(-(self.spacing() + margin),
                                -(self.spacing() - ITEM_TEXT_RISE), 0, 0)

    def _refit(self, *_args):
        """Ask the layout for the height the names need. A method, never
        a lambda: Qt resets the list's model as it takes the list apart,
        and a lambda is still called then, on a list already gone, which
        put an error in the user's log at every close."""
        self.updateGeometry()

    def _moved(self, *_args):
        self.clearSelection()
        self.reordered.emit(self.texts())
        self.updateGeometry()

    def mouseReleaseEvent(self, event):
        # The selection is only what a drag carries: no name stays lit.
        super().mouseReleaseEvent(event)
        self.clearSelection()

    def texts(self):
        return [self.item(i).text() for i in range(self.count())]

    def set_ordering(self, on):
        # A view drags only its selected items, so in Order Mode a press
        # must select the name (with `show_names` making each item
        # selectable); with NoSelection no drag ever starts.
        self.setSelectionMode(QAbstractItemView.SingleSelection if on
                              else QAbstractItemView.NoSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove if on
                             else QAbstractItemView.NoDragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(on)
        self.setDropIndicatorShown(on)

    def heightForWidth(self, width):
        """As tall as the rows the names take at `width`, and one row's
        room with nobody in it. The rows are packed as the view packs
        them (`QListModeViewBase::doStaticLayout` in Qt's
        qlistview.cpp): a name starts `spacing()` past the room the one
        before took, its own `spacing()` included, and a row is full
        when the next name would reach the viewport's right edge."""
        gap = self.spacing()
        margins = self.viewportMargins()
        room = (width - 2 * self.frameWidth() - margins.left()
                - margins.right())
        x, top, tallest = gap, gap, 0
        for row in range(self.count()):
            hint = self.sizeHintForIndex(self.model().index(row, 0))
            step = hint.width() + gap
            if x + step >= room:
                x, top, tallest = gap, top + gap + tallest, 0
            tallest = max(tallest, hint.height() + gap)
            x += gap + step
        bottom = top + tallest
        if not self.count():
            bottom = self.fontMetrics().height() + 2 * gap + 4 + gap
        return (bottom + margins.top() + margins.bottom()
                + 2 * self.frameWidth())


class ExcludePanel(Panel):
    """Whose MFs a run leaves alone: names ticked, or in Order Mode
    names in an order, each keeping its MFs from those after it."""

    toggled_name = Signal(str, bool)
    all_none = Signal(bool)
    order_mode = Signal(bool)
    reordered = Signal(list)
    reset_order = Signal()

    def __init__(self, parent=None):
        super().__init__(view.EXCLUDE_TITLE, parent, name="exclude",
                         body_spacing=spacing.BLOCK)
        self.list = FlowList(self)
        self.list.itemClicked.connect(self._clicked)
        self.list.reordered.connect(self.reordered.emit)
        self.body.addWidget(self.list)
        controls = spacing.vbox(None, spacing.ROWS)
        row = spacing.hbox(None, spacing.GROUP)
        self.second_row = spacing.hbox(None, spacing.GROUP)
        self.rows = (row, self.second_row)
        buttons = spacing.hbox(None, spacing.SET)
        self.all_button = QPushButton("All", self)
        self.none_button = QPushButton("None", self)
        self.reset_button = QPushButton(view.RESET_ORDER_LABEL, self)
        self.all_button.clicked.connect(lambda: self.all_none.emit(True))
        self.none_button.clicked.connect(lambda: self.all_none.emit(False))
        self.reset_button.clicked.connect(self.reset_order.emit)
        for button in (self.all_button, self.none_button,
                       self.reset_button):
            buttons.addWidget(button)
        row.addLayout(buttons)
        self.order_box = QCheckBox(view.ORDER_MODE_LABEL, self)
        self.order_box.setObjectName("order_mode")
        self.order_box.toggled.connect(self.order_mode.emit)
        row.addWidget(self.order_box)
        self.order_note = label(view.ORDER_MODE_NOTE, self, tone="fg_dim",
                                wrap=True)
        row.addWidget(self.order_note, 1)
        controls.addLayout(row)
        controls.addLayout(self.second_row)
        self.body.addLayout(controls)
        self.body.addStretch(1)
        self.ordered = False
        self.show_ordering(False)
        bold = QFont(self.font())
        bold.setBold(True)
        self.fonts = {"plain": QFont(self.font()), "selected": bold,
                      "kept": struck(self.font())}

    def two_rows(self):
        """The Order Mode box and its note on a row under the buttons,
        for a panel too narrow to hold them beside."""
        first, second = self.rows
        for widget in (self.order_box, self.order_note):
            first.removeWidget(widget)
        second.addWidget(self.order_box)
        second.addWidget(self.order_note, 1)
        first.addStretch(1)

    def show_ordering(self, on):
        """Order Mode's buttons, or All and None."""
        self.ordered = on
        self.all_button.setVisible(not on)
        self.none_button.setVisible(not on)
        self.reset_button.setVisible(on)
        with_blocked = _blocked(self.order_box)
        self.order_box.setChecked(on)
        del with_blocked
        self.list.set_ordering(on)

    def show_names(self, rows):
        """`rows`: (name, ticked or None in Order Mode, colour, mark),
        the mark one of `fonts`; colour a name of `COLORS` or #rrggbb,
        None for the ordinary foreground."""
        from .widgets import colour
        texts = [row[0] for row in rows]
        if self.list.texts() != texts:
            self.list.clear()
            for name in texts:
                self.list.addItem(QListWidgetItem(name))
        for index, (_name, ticked, tone, mark) in enumerate(rows):
            item = self.list.item(index)
            flags = Qt.ItemIsEnabled
            if ticked is None:
                flags |= Qt.ItemIsDragEnabled | Qt.ItemIsSelectable
                item.setData(Qt.CheckStateRole, None)
            else:
                item.setCheckState(Qt.Checked if ticked else Qt.Unchecked)
            item.setFlags(flags)
            item.setForeground(colour(tone or "fg"))
            item.setFont(self.fonts[mark])
        # A name's font and tick change its width, and the rows with it.
        self.list.updateGeometry()

    def _clicked(self, item):
        """A click anywhere on a name ticks it, as on a checkbox's text:
        the list's own toggle is the indicator alone."""
        if self.ordered:
            return
        on = item.checkState() != Qt.Checked
        item.setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.toggled_name.emit(item.text(), on)

    def ticks(self):
        return {self.list.item(i).text():
                self.list.item(i).checkState() == Qt.Checked
                for i in range(self.list.count())}


# --------------------------------------------------------------- Results

RESULT_SAMPLES = {"score": "100.0 (E)", "sets": "Battlefield + Tetra's "
                  "Authority", "atk": "99999", "hp": "99999", "def": "9999",
                  "crate": "100.0", "cdmg": "300.0", "element": "99.9",
                  "extra": "99.9", "dot": "99.9", "ego": "999"}


class ResultsPanel(Panel):
    """The run's builds, best first, and what the run is doing."""

    def __init__(self, parent=None):
        super().__init__("Results", parent, framed=False, name="results")
        self.status = label(view.READY_TEXT, self, tone="fg_dim")
        self.status.setObjectName("progress")
        self.header.insertWidget(1, self.status)
        self.table = RowsTable(view.RESULT_COLUMNS, self,
                               samples=RESULT_SAMPLES, stretch="sets",
                               name="results_table", sorts=True)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.addWidget(self.table, 1)

    def set_status(self, text):
        self.status.setText(text)


DETAIL_SAMPLES = {"slot": "VI Imagination", "set": "Battlefield Evolution",
                  "main": "Instinct% 24.0%", "lvl": "15",
                  "sub1": "CDMG% 10.4%", "sub2": "CDMG% 10.4%",
                  "sub3": "CDMG% 10.4%", "sub4": "CDMG% 10.4%",
                  "gs": "100-100", "owner": "Heidemarie"}


class DetailPanel(Panel):
    """The picked build's six MFs, by slot."""

    def __init__(self, parent=None):
        super().__init__("Selected Build", parent, framed=False,
                         name="detail")
        tags = {f"r{r}": colour for r, colour in RARITY_COLORS.items()}
        tags[OWN_FRAGMENT_TAG] = "green"
        self.table = RowsTable(view.DETAIL_COLUMNS, self,
                               samples=DETAIL_SAMPLES, stretch="owner",
                               tags=tags, rows_shown=6, name="detail_table")
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.addWidget(self.table)
        self.body.addStretch(1)


class Parts:
    """Every part of the tab, made once; an arrangement places them."""

    def __init__(self, parent=None):
        self.combatant = CombatantBlock(parent)
        self.buttons = RunButtons(parent)
        self.filters = FiltersBlock(parent)
        self.help = help_text(parent)
        self.stats = StatsPanel(parent)
        self.element = ElementPanel(parent)
        self.important = ImportantPanel(parent)
        self.have = HavePanel(parent)
        self.sets = SetsPanel(parent)
        self.exclude = ExcludePanel(parent)
        self.results = ResultsPanel(parent)
        self.detail = DetailPanel(parent)
        self.element.hide()
