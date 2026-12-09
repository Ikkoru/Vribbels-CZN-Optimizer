"""The Gear Score tab: how a Gear Score is worked out, the weight of
each stat, and the saved weight presets.

**The weights in effect are the window's** (`MainWindow.scoring`, a
`views.scoring.AppliedWeights`), not this tab's fields: a snapshot is
scored with them before this tab is built, and a field edited but not
applied changes nothing. Every apply rescores the loaded fragments and
emits `weights_applied`; a save, a delete or an assignment emits
`presets_changed`, for the tabs that list presets or score by them.

The words and every rule are `views.scoring`'s, shared with the Tk tab.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics, QTextCursor, QTextOption
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox,
                               QDoubleSpinBox, QLineEdit, QMessageBox,
                               QPushButton, QTextEdit, QWidget)

import error_log
from preset_manager import UNREAD
from views import scoring as view

from . import spacing, theme
from .tables import KeyedTable, KeyedTableView
from .widgets import Asks, Panel, label, tab_header

# Past the widest label of a tab-aligned block, to its values' stop.
TAB_SLACK = 8
# The labels each block of the explanation lines its values up after:
# the roll table, and the two Potential lines, each a stop of its own.
ROLL_LABELS = ("Flat ATK", "Flat DEF", "Flat HP", "ATK%/DEF%/HP%", "CRate",
               "CDMG", "Extra DMG%/DoT%", "Ego")
POTENTIAL_LABELS = ("Low", "High")
# A weight's range: wide, because a negative weight marks a stat
# harmful, and bounded, so a typed 1e9 cannot reach every score.
WEIGHT_RANGE = (-99999.0, 99999.0)
# The places a weight is held to: as many as a shipped preset carries.
WEIGHT_DECIMALS = 3
# How many rows of presets the list asks room for.
PRESET_ROWS = 8


class WeightSpin(QDoubleSpinBox):
    """A weight to `WEIGHT_DECIMALS` places, shown without trailing
    zeros but with one decimal at least (1.0, 0.229). Its arrows and its
    wheel step 0.1, one step a wheel notch (Qt's own wheel steps three).
    What is typed is held to `WEIGHT_RANGE` as it is typed; a value out
    of it or not a number goes back to the last good one when focus
    leaves.

    **The decimals are the value's, not only its display**: a
    QDoubleSpinBox rounds the value it holds to them, so at one decimal
    a preset's 0.229 became 0.2 in the field, and Apply Current Weights
    or Save Weights Preset As took the rounded weights. The shipped
    presets carry three; `check_qt_scoring` holds a preset's weights
    through the fields unrounded."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDecimals(WEIGHT_DECIMALS)
        self.setRange(*WEIGHT_RANGE)
        self.setSingleStep(0.1)
        self.setValue(1.0)
        self.setKeyboardTracking(False)
        self.setCorrectionMode(QAbstractSpinBox.CorrectToPreviousValue)
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

    def textFromValue(self, value):
        text = f"{value:.{WEIGHT_DECIMALS}f}".rstrip("0")
        return text + "0" if text.endswith(".") else text

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        step = (delta > 0) - (delta < 0)
        if step:
            self.stepBy(step)
        event.accept()

    def sizeHint(self):
        # As wide as "-0.000" and a little, not as wide as the range's
        # ends: Qt sizes a spin box to its longest possible text.
        hint = super().sizeHint()
        metrics = QFontMetrics(self.font())
        wide = metrics.horizontalAdvance("-0." + "0" * WEIGHT_DECIMALS) \
            + metrics.horizontalAdvance("0") * 2
        arrows = hint.width() - metrics.horizontalAdvance(
            self.textFromValue(self.minimum()))
        hint.setWidth(wide + max(arrows, 0))
        return hint

    def minimumSizeHint(self):
        return self.sizeHint()


def _stop(metrics, labels):
    return max(metrics.horizontalAdvance(f" - {lab}:") for lab in labels) \
        + TAB_SLACK


def explanation_text(parent=None):
    """How Gear Score Works: the explanation, its two aligned blocks on
    tab stops of their own (the roll table's and the Potential lines'),
    each from its own labels. Read-only, wrapped, in the prose face."""
    text = QTextEdit(parent)
    text.setObjectName("gs_explanation")
    text.setReadOnly(True)
    text.setUndoRedoEnabled(False)
    text.setFont(theme.font("prose"))
    text.setPlainText(view.EXPLANATION)
    metrics = QFontMetrics(text.font())
    rolls = _stop(metrics, ROLL_LABELS)
    potential = _stop(metrics, POTENTIAL_LABELS)
    block = text.document().begin()
    while block.isValid():
        if "\t" in block.text():
            stripped = block.text().lstrip()
            own = potential if stripped.startswith(
                tuple(f"- {lab}:" for lab in POTENTIAL_LABELS)) else rolls
            cursor = QTextCursor(block)
            fmt = block.blockFormat()
            fmt.setTabPositions([QTextOption.Tab(own, QTextOption.LeftTab)])
            cursor.setBlockFormat(fmt)
        block = block.next()
    text.moveCursor(QTextCursor.Start)
    return text


class ScoringTab(QWidget, Asks):
    """The Gear Score tab over `core`; `window` the main window, None
    for a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("scoring_tab")
        self.core = core
        self._init_asks(window)
        self.applied = getattr(window, "scoring", None) \
            or view.AppliedWeights(self.preset_manager)
        self.spins = {}
        self._build()
        self._set_fields(self.applied.weights)
        self.status.setText(self.applied.status())
        self.refresh_presets()
        if window is not None and hasattr(window, "presets_changed"):
            window.presets_changed.connect(self.refresh_presets)

    # ------------------------------------------------------------ context

    @property
    def preset_manager(self):
        return getattr(self.core, "preset_manager", None)

    @property
    def character_preset_manager(self):
        return getattr(self.core, "character_preset_manager", None)

    # ------------------------------------------------------------ layout

    def _build(self):
        page = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)
        page.addLayout(tab_header("Gear Score Calculation",
                                  "Configure how gear scores are calculated",
                                  self))
        halves = spacing.hbox(None, spacing.GROUP)
        explain = Panel("How Gear Score Works", self, name="gs_explain")
        self.explanation = explanation_text(explain.frame)
        explain.body.addWidget(self.explanation, 1)
        halves.addWidget(explain, 1)
        halves.addWidget(self._config_panel(), 1)
        page.addLayout(halves, 1)

    def _config_panel(self):
        panel = Panel("Stat Weight Configuration", self, name="gs_config")
        body = panel.body
        frame = panel.frame
        body.addWidget(label("Adjust weights for custom scoring "
                             "(1.0 = normal)", frame, tone="fg_dim"))
        top = spacing.hbox(None, spacing.GROUP)
        top.addLayout(self._stat_columns(frame), 0)
        top.addLayout(self._buttons(frame), 0)
        top.addStretch(1)
        body.addLayout(top)
        spacing.add_gap(body, spacing.BLOCK)
        self.status = label(view.APPLIED_DEFAULT, frame, tone="fg_dim")
        self.status.setObjectName("weight_status")
        body.addWidget(self.status)
        self.presets = KeyedTable([("marker", "", "c"),
                                   ("name", "Preset", "w")], self)
        self.preset_list = KeyedTableView(self.presets, frame,
                                          stretch="name", name="preset_list",
                                          search=1)
        self.preset_list.horizontalHeader().hide()
        self.preset_list.setSelectionMode(
            QAbstractItemView.ExtendedSelection)
        self.preset_list.fit_columns({"marker": [view.ASSIGNED_ICON]})
        self.preset_list.doubleClicked.connect(self._double_clicked)
        body.addWidget(self.preset_list, 1)
        return panel

    def _stat_columns(self, parent):
        """The weights, two columns of label and field; each column's
        labels as wide as its own longest."""
        columns = spacing.hbox(None, spacing.GROUP)
        grids = [spacing.grid(None, spacing.CONTROL, spacing.ROWS)
                 for _ in (0, 1)]
        for index, (stat, name) in enumerate(view.STAT_DISPLAY_NAMES):
            row, column = divmod(index, 2)
            spin = WeightSpin(parent)
            spin.setObjectName(f"weight_{stat}")
            self.spins[stat] = spin
            grids[column].addWidget(label(view.stat_label(stat, name),
                                          parent), row, 0)
            grids[column].addWidget(spin, row, 1)
        for grid in grids:
            # The rows at the top: the right column has one row fewer.
            grid.setRowStretch(grid.rowCount(), 1)
            columns.addLayout(grid)
        return columns

    def _buttons(self, parent):
        """Apply and Reset at the top, level with the first weights;
        the preset name and its buttons at the foot, level with the
        last. Two grids, their columns split alike, with the stretch
        between them."""
        column = spacing.vbox(None, spacing.ROWS)
        top = spacing.grid(None, spacing.SET, spacing.ROWS)
        foot = spacing.grid(None, spacing.SET, spacing.ROWS)

        def button(text, slot, name):
            made = QPushButton(text, parent)
            made.setObjectName(name)
            made.clicked.connect(slot)
            return made

        top.addWidget(button("Apply Current Weights",
                             self.apply_current, "apply_current"), 0, 0)
        top.addWidget(button("Reset Current Weights",
                             self.reset_current, "reset_current"), 0, 1)
        foot.addWidget(label("Preset Name:", parent), 0, 1)
        foot.addWidget(button("Save Weights Preset As",
                              self.save_preset, "save_preset"), 1, 0)
        self.preset_name = QLineEdit(parent)
        self.preset_name.setObjectName("preset_name")
        foot.addWidget(self.preset_name, 1, 1)
        foot.addWidget(button("Apply Selected Preset",
                              self.apply_selected, "apply_selected"), 2, 0)
        foot.addWidget(button("Delete Selected Presets",
                              self.delete_selected, "delete_selected"), 2, 1)
        for grid in (top, foot):
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
        column.addLayout(top)
        column.addStretch(1)
        column.addLayout(foot)
        return column

    # ------------------------------------------------------------ weights

    def field_weights(self):
        return {stat: spin.value() for stat, spin in self.spins.items()}

    def _set_fields(self, weights):
        for stat, value in view.padded(weights).items():
            if stat in self.spins:
                self.spins[stat].setValue(value)

    def _apply(self, weights, preset, status):
        """`weights` in effect, from `preset` or none: every fragment
        rescored, the tabs that show scores told."""
        self.applied.apply(weights, preset)
        window = self.window_
        if window is not None and hasattr(window, "rescore"):
            window.rescore()
        else:
            self.applied.score(
                getattr(self.core.optimizer, "fragments", None) or [])
        self.status.setText(status)
        if window is not None and hasattr(window, "weights_applied"):
            window.weights_applied.emit()

    def _select(self, name):
        if self.preset_manager is not None:
            self.preset_manager.set_selected(name)

    def apply_current(self):
        """What the fields hold, as custom weights."""
        self._select(None)
        self._apply(self.field_weights(), None, view.APPLIED_CUSTOM)

    def reset_current(self):
        """Every field to 1.0, applied as the default."""
        self._set_fields(view.default_weights())
        self._select(None)
        self._apply(view.default_weights(), None, view.APPLIED_DEFAULT)

    def apply_preset(self, name):
        pm = self.preset_manager
        weights = pm.get_preset(name) if pm is not None else None
        if weights is None:
            self.tell("Error", f"Preset '{name}' was not found.",
                      QMessageBox.Critical)
            self.refresh_presets()
            return False
        self._set_fields(weights)
        self._select(name)
        self._apply(weights, name, view.APPLIED % name)
        return True

    def apply_selected(self):
        """The one preset selected in the list."""
        names = self.selected_names()
        if len(names) > 1:
            self.tell("Multiple Presets Selected",
                      f"Please select only one preset to apply.\n\n"
                      f"You currently have {len(names)} presets selected.",
                      QMessageBox.Critical)
            return
        if not names:
            self.tell("No Preset Selected",
                      "Please select a preset from the list to apply.",
                      QMessageBox.Warning)
            return
        self.apply_preset(names[0])

    def _double_clicked(self, index):
        self.apply_preset(self.presets.keys[index.row()])

    def save_preset(self):
        """The fields saved under the name typed, and applied."""
        pm = self.preset_manager
        name = self.preset_name.text().strip()
        if not name:
            self.tell("Invalid Preset Name",
                      "Please enter a name for the preset in the Preset "
                      "Name field.", QMessageBox.Critical)
            return
        if pm is None:
            return
        if pm.has_preset(name) and not self.ask(
                "Overwrite Preset",
                f"A preset named '{name}' already exists.\n\n"
                f"Overwrite it with the current weights?"):
            return
        weights = self.field_weights()
        try:
            pm.save_preset(name, weights, set_selected=True)
        except Exception as exc:                         # noqa: BLE001
            self.tell("Error", f"Failed to save preset: {exc}",
                      QMessageBox.Critical)
            return
        self.preset_name.clear()
        self._apply(weights, name, view.APPLIED % name)
        self._presets_changed()

    def delete_selected(self):
        """The presets selected, after asking; a combatant assigned one
        goes back to the default."""
        pm = self.preset_manager
        names = self.selected_names()
        if not names:
            self.tell("No Preset Selected",
                      "Please select one or more presets to delete.",
                      QMessageBox.Warning)
            return
        if pm is None:
            return
        if pm.is_corrupted():
            self.tell("Presets File Unreadable", UNREAD, QMessageBox.Warning)
            return
        if not self.ask("Confirm Delete", view.delete_question(names)):
            return
        try:
            pm.delete_presets(names)
        except Exception as exc:                         # noqa: BLE001
            self.tell("Error", f"Failed to delete preset(s): {exc}",
                      QMessageBox.Critical)
            return
        cpm = self.character_preset_manager
        if cpm is not None:
            for name in names:
                try:
                    cpm.remove_assignments_to(name)
                except Exception:                        # noqa: BLE001
                    error_log.note(f"unassigning deleted preset {name!r}")
        if self.applied.preset in names:
            # The weights stay as they are; only their name goes.
            self.applied.apply(self.applied.weights, None)
            self.status.setText(view.APPLIED_CUSTOM)
            if self.window_ is not None and hasattr(self.window_,
                                                    "weights_applied"):
                self.window_.weights_applied.emit()
        self._presets_changed()

    def _presets_changed(self):
        window = self.window_
        if window is not None and hasattr(window, "presets_changed"):
            # The list redraws through its own connection.
            window.presets_changed.emit()
        else:
            self.refresh_presets()

    # ------------------------------------------------------------ list

    def selected_names(self):
        rows = sorted(index.row() for index in
                      self.preset_list.selectionModel().selectedRows())
        return [self.presets.keys[row] for row in rows]

    def refresh_presets(self):
        """The presets, a marker beside each a combatant is assigned,
        and the one applied selected."""
        pm = self.preset_manager
        names = list(pm.get_preset_names()) if pm is not None else []
        cpm = self.character_preset_manager
        rows = view.preset_rows(names, cpm.assignments if cpm else None)
        self.presets.sync([(name, [(icon, "accent" if icon else None),
                                   (name, None)]) for name, icon in rows])
        chosen = pm.selected_preset if pm is not None else None
        if chosen and chosen in names:
            self.preset_list.select_key(chosen)
