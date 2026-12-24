"""The Combatants tab: the roster as a sortable list, and the selected
combatant's card, partner and equipped Memory Fragments.

**The list is brought to new rows in place** (`tables.KeyedTable`): a
reload, a sort or a preset assigned keeps the selection and the scroll
on the same combatant, and repaints only the rows that moved or
changed. A reload whose `views.heroes.display_signature` is unchanged
does nothing at all.

**Each row is one colour, its Element's** -- faded toward the dim
foreground for a combatant not owned -- as the Tk list could only do.
The model colours per cell; one colour a row is a choice kept from the
Tk tab, where the colour says the Element across the whole row.

**Gear Scores here are by each combatant's own preset**, never the
applied weights; the list's GS column and the cells' agree.

The words, the rows and every value shown are `views.heroes`'s, shared
with the Tk tab; the tab stops are the Tk tab's stated numbers.
"""

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QPalette,
                           QTextBlockFormat, QTextCharFormat, QTextCursor,
                           QTextOption)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QMessageBox,
                               QSizePolicy, QWidget)

import excursions
import presents
import sortie_progress
from game_data import (ATTRIBUTE_COLORS, RARITY_BG_COLORS, RARITY_COLORS,
                       get_character_by_name)
from game_data.potential_7 import node_words
from views import heroes as view
from views.heroes import compute_fragment_gs, compute_gs_bounds
from views.palette import COLORS

from . import spacing
from .tables import KeyedTable, KeyedTableView
from .widgets import Asks, Panel, TipText, label, tip_format

# The Character card's tab stops, logical px from the text's left edge:
# the stat block's two label-value pairs (each carries the indent as
# well), and the node lines' level and description.
CHAR_TAB_VAL1 = 50
CHAR_TAB_NAME2 = 58
CHAR_TAB_VAL2 = 136
CHAR_NODE_TAB_LEVEL = 67
CHAR_NODE_TAB_DESC = 72
# The card's and the partner's text inset, (across, down): the text
# panels' contents run to their frame, and the inset is the text's.
TEXT_INSET = (4, 1)

# One Equipped Memory Fragments cell: its width, stated (the set
# description wraps to it), the inset of its text across and down, and
# the room under each of its lines but the set description's.
GEAR_CELL_W = 391
GEAR_CELL_INSET = (4, 1)
GEAR_LINE_GAP = 4
# Rows of set description a cell is made to hold. A longer one takes
# its room from the gaps between the cell's lines, so every cell stays
# one height (`GearCell.show_piece`).
GEAR_SET_ROWS = 3
# A substat's roll-quality stop (right) and where its text starts
# (left).
GEAR_TAB_QUALITY = 20
GEAR_TAB_SUB = 26
# Between GS and Potential, and between a slot's name and its level.
GEAR_GS_POT_GAP = "  "
GEAR_SLOT_LEVEL_GAP = "  "
# Cell (slot, row, column): the game's own arrangement of the slots.
GEAR_SLOTS = ((3, 0, 0), (4, 0, 1), (2, 1, 0), (5, 1, 1), (1, 2, 0),
              (6, 2, 1))
QUALITY_TIP = ("How close to perfect this substat rolled (%). "
               "Not Gear Score.")
# A gear cell's runs' colours, by `views.heroes.gear_cell`'s tags.
GEAR_TONES = {"gs": "accent", "pot": "fg_dim", "quality": "accent",
              "default": "fg", "added": "fg", "max_roll": "green",
              "min_roll": "red", "normal": "yellow", "set_live": "fg",
              "set_dim": "fg_dim", "placeholder": "fg_dim"}
GEAR_BOLD = ("rarity", "gs")
# Headings this list draws in place of the shared titles: Tk stalls on
# an emoji (`check_bmp_glyphs`), Qt does not.
HEADINGS = {"present": "\N{WRAPPED PRESENT}"}
# Which columns read left; the rest are centred.
LEFT_COLUMNS = ("name", "partner", "preset")
# The longest combatant name the preset caption is sized for.
CAPTION_NAME = "Heidemarie"
# Characters of preset name the dropdown shows at its narrowest.
PRESET_CHARS = 24


def row_colour(tag):
    """The colour of a row tagged `tag` (`views.heroes.row_cells`)."""
    missing = tag.startswith(view.HERO_TAG_MISSING)
    element = tag[len(view.HERO_TAG_MISSING):] if missing else tag
    if element in ATTRIBUTE_COLORS:
        tone = ATTRIBUTE_COLORS[element]
        return view._fade(tone, COLORS["fg_dim"], view.HERO_MISSING_FADE) \
            if missing else tone
    return "fg_dim" if missing else "fg"


def _tab(position, kind):
    return QTextOption.Tab(position, kind)


def char_content_px(metrics):
    """The widest line the Character card can show, over every line
    the tables can produce, not the roster's: the card is sized for it
    and never moves between combatants."""
    measure = metrics.horizontalAdvance
    widths = [measure(line) for line in view.char_card_plain_lines()]
    widths.append(measure(view.CHAR_SUBLIST_INDENT) + CHAR_TAB_VAL2)
    widths.append(CHAR_NODE_TAB_DESC + view.widest_node_wording(measure)[1])
    return max(widths)


class CharacterCard(TipText):
    """The Character card: the stat block, the Affinity bonus, the
    Sets and the Potential nodes, each block on its own tab stops; a
    node whose words the game client has is underlined and carries
    them as its tip. Unwrapped, as wide as its widest possible line."""

    def __init__(self, parent=None):
        super().__init__(parent, wrap=False, inset=TEXT_INSET)
        self.setObjectName("character_card")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        metrics = QFontMetrics(self.font())
        self.content_px = char_content_px(metrics)
        # A pixel past the widest line: the layout's line can end a
        # fraction past its advance, and an unwrapped line clips.
        self.setFixedWidth(self.content_px + 2 * TEXT_INSET[0]
                           + 2 * self.frameWidth() + 1)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.res_id = None

    def show_card(self, card, res_id):
        self.res_id = res_id
        self.show_text(card)
        indent = QFontMetrics(self.font()).horizontalAdvance(
            view.CHAR_SUBLIST_INDENT)
        stats = [_tab(indent + CHAR_TAB_VAL1, QTextOption.RightTab),
                 _tab(indent + CHAR_TAB_NAME2, QTextOption.LeftTab),
                 _tab(indent + CHAR_TAB_VAL2, QTextOption.RightTab)]
        nodes = [_tab(CHAR_NODE_TAB_LEVEL, QTextOption.RightTab),
                 _tab(CHAR_NODE_TAB_DESC, QTextOption.LeftTab)]
        tags = dict(view.card_line_tags(card))
        half = (QFontMetrics(self.font()).lineSpacing() + 1) // 2
        document = self.document()
        for number in range(1, document.blockCount() + 1):
            block = document.findBlockByNumber(number - 1)
            fmt = QTextBlockFormat(block.blockFormat())
            tag = tags.get(number)
            fmt.setTabPositions(nodes if tag == view.CHAR_NODE_TAG
                                else stats)
            if tag == view.CHAR_BLOCK_TAG:
                fmt.setTopMargin(half)
            QTextCursor(block).setBlockFormat(fmt)
        wires = {view._node_words_tag(w): w for w in view.CHAR_NODE_WORDS}
        for tag, number, column in view.node_word_spans(card, res_id):
            block = document.findBlockByNumber(number - 1)
            cursor = QTextCursor(block)
            cursor.setPosition(block.position() + column)
            cursor.setPosition(block.position() + block.length() - 1,
                               QTextCursor.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setFontUnderline(True)
            tip_format(fmt, node_words(res_id, wires[tag]) or "")
            cursor.mergeCharFormat(fmt)
        self.moveCursor(QTextCursor.Start)


class GearCell(TipText):
    """One Equipped Memory Fragments cell: the top row (main stat, GS
    and Potential centred, the slot and its level at the right), the
    substat rows on their quality and text stops, and the set's line
    wrapped below. Its background is the fragment's rarity's. A stated
    width and the height its lines need, the same for every cell."""

    def __init__(self, slot, parent=None):
        super().__init__(parent, wrap=True, inset=GEAR_CELL_INSET)
        self.slot = slot
        self.setObjectName(f"gear_cell_{slot}")
        self.setFrameShape(TipText.Box)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedWidth(GEAR_CELL_W)
        self.text_w = GEAR_CELL_W - 2 * self.frameWidth() \
            - 2 * GEAR_CELL_INSET[0]
        self.setFixedHeight(self._height())

    def _height(self):
        """What the tallest content takes: a top row, every substat
        row, and `GEAR_SET_ROWS` rows of set description, laid out in
        this cell's own document at the cell's width. The view sets the
        document's width only once it is laid out, so it is set here
        for the measure."""
        lines = [("toprow", None, [("Main", ("rarity",))])]
        lines += [("subrow", (), [("\t0\t0", ("default",))])] \
            * view.GEAR_SUBSTAT_ROWS
        lines.append((None, ("set_dim",),
                      [(chr(0x2028).join("x" * GEAR_SET_ROWS),
                        ("set_dim",))]))
        self._render(lines)
        document = self.document()
        document.setTextWidth(GEAR_CELL_W - 2 * self.frameWidth())
        height = document.size().height()
        self.clear()
        return int(height + 0.999) + 2 * self.frameWidth()

    def _format(self, tags, rarity):
        fmt = QTextCharFormat()
        tone = rarity if "rarity" in tags else next(
            (GEAR_TONES[t] for t in tags if t in GEAR_TONES), "fg")
        fmt.setForeground(QColor(COLORS.get(tone, tone)))
        if any(t in GEAR_BOLD for t in tags):
            fmt.setFontWeight(QFont.Bold)
        if "quality" in tags:
            tip_format(fmt, QUALITY_TIP)
        return fmt

    def _overflow(self):
        """How far the cell's text runs past it, in pixels."""
        document = self.document()
        document.setTextWidth(self.width() - 2 * self.frameWidth())
        return document.size().height() - (self.height()
                                           - 2 * self.frameWidth())

    def _render(self, lines, rarity="fg_dim", gap=GEAR_LINE_GAP):
        self.clear()
        self.apply_inset()
        cursor = QTextCursor(self.document())
        width = getattr(self, "text_w", GEAR_CELL_W)
        stops = {"toprow": [_tab(width // 2, QTextOption.CenterTab),
                            _tab(width, QTextOption.RightTab)],
                 "subrow": [_tab(GEAR_TAB_QUALITY, QTextOption.RightTab),
                            _tab(GEAR_TAB_SUB, QTextOption.LeftTab)]}
        for line_tag, newline_tags, runs in lines:
            if newline_tags is not None:
                cursor.insertBlock()
            block = QTextBlockFormat()
            block.setTabPositions(stops.get(line_tag, []))
            # The room under each line but the last, the set's.
            if line_tag is not None:
                block.setBottomMargin(gap)
            cursor.setBlockFormat(block)
            for text, tags in runs:
                cursor.insertText(text, self._format(tags, rarity))

    def show_piece(self, slot_num, piece, gear, piece_gs):
        if piece is None:
            rarity, background = "fg_dim", COLORS["bg_light"]
        else:
            rarity = RARITY_COLORS.get(piece.rarity_num, COLORS["fg"])
            background = RARITY_BG_COLORS.get(piece.rarity_num,
                                              COLORS["bg_light"])
        pal = self.palette()
        pal.setColor(QPalette.Base, QColor(background))
        self.setPalette(pal)
        lines = view.gear_cell(slot_num, piece, gear, piece_gs,
                               GEAR_GS_POT_GAP, GEAR_SLOT_LEVEL_GAP)
        self._render(lines, rarity)
        over = self._overflow()
        if over > 0:
            # A gap under each line but the last, the set's.
            self._render(lines, rarity, max(
                0, GEAR_LINE_GAP - math.ceil(over / (len(lines) - 1))))
        self.moveCursor(QTextCursor.Start)


class HeroesTab(QWidget, Asks):
    """The Combatants tab over `core`; `window` the main window, None
    for a tab built alone."""

    def __init__(self, core, window=None):
        super().__init__()
        self.setObjectName("heroes_tab")
        self.core = core
        self._init_asks(window)
        self.sort_col, self.sort_reverse = "name", False
        self.rows = {}
        self.current = None
        self.signature = None
        self.cells = {}
        self._build()
        if window is not None:
            if hasattr(window, "data_loaded"):
                window.data_loaded.connect(self.refresh_after_load)
            if hasattr(window, "presets_changed"):
                window.presets_changed.connect(self.refresh_heroes)
        self.refresh_heroes()

    # ------------------------------------------------------------ context

    @property
    def optimizer(self):
        return self.core.optimizer

    @property
    def settings_manager(self):
        return getattr(self.core, "settings_manager", None)

    @property
    def preset_manager(self):
        return getattr(self.core, "preset_manager", None)

    @property
    def character_preset_manager(self):
        return getattr(self.core, "character_preset_manager", None)

    # ------------------------------------------------------------ layout

    def _build(self):
        page = spacing.hbox(self, spacing.GROUP, spacing.EDGE)
        left = spacing.vbox(None, spacing.BLOCK)
        self.user_line = label("No data loaded", self)
        self.user_line.setObjectName("user_line")
        left.addWidget(self.user_line)
        columns = [(key, HEADINGS.get(key, title),
                    "w" if key in LEFT_COLUMNS else "c")
                   for key, title in zip(view.HERO_COL_IDS,
                                         view.HERO_COL_TITLES, strict=True)]
        self.model = KeyedTable(columns, self)
        self.list = KeyedTableView(self.model, self, stretch="preset",
                                   name="hero_list", narrow=True)
        self.list.heading.connect(self.sort_heroes)
        self.list.picked.connect(self.show_details)
        left.addWidget(self.list, 1)
        page.addLayout(left, 1)
        page.addLayout(self._detail(), 0)

    def _detail(self):
        # The heading and the preset it assigns are the block's title:
        # BLOCK under them; the panels below them UNRELATED apart.
        column = spacing.vbox(None, spacing.BLOCK)
        panels = spacing.vbox(None, spacing.UNRELATED)
        # One row: the name, the preset caption beside its dropdown,
        # the roster's checkbox at the right. The Tk tab puts the
        # caption over the dropdown; at the design height that second
        # row is what the Character card needs to show its last lines.
        title = spacing.hbox(None, spacing.GROUP)
        self.name = label("Select a combatant", self, font="heading")
        self.name.setObjectName("hero_name")
        title.addWidget(self.name, 0, Qt.AlignVCenter)
        assign = spacing.hbox(None, spacing.CONTROL)
        self.preset_caption = label(view.PRESET_ASSIGN % "(no selection)",
                                    self)
        # As wide as the longest name makes it: the dropdown stays put
        # from one combatant to the next.
        self.preset_caption.setMinimumWidth(
            QFontMetrics(self.font()).horizontalAdvance(
                view.PRESET_ASSIGN % CAPTION_NAME))
        assign.addWidget(self.preset_caption)
        self.preset_combo = QComboBox(self)
        self.preset_combo.setObjectName("preset_combo")
        self.preset_combo.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.preset_combo.setMinimumContentsLength(PRESET_CHARS)
        self.preset_combo.activated.connect(self._preset_chosen)
        assign.addWidget(self.preset_combo, 1)
        title.addLayout(assign, 1)
        sm = self.settings_manager
        self.show_missing = QCheckBox("Show missing characters", self)
        self.show_missing.setObjectName("show_missing")
        self.show_missing.setChecked(
            bool(sm.get(view.HERO_SHOW_MISSING_KEY, False)) if sm else False)
        self.show_missing.toggled.connect(self._show_missing_toggled)
        title.addWidget(self.show_missing, 0, Qt.AlignVCenter)
        column.addLayout(title)
        column.addLayout(panels, 1)

        info = spacing.hbox(None, spacing.GROUP)
        card = Panel("Character", self, name="character_panel")
        # The text panels run their text box to the frame, its
        # background reaching the border, as the Tk tab's do; the
        # inset is the text's own (`TEXT_INSET`).
        spacing.set_margins(card.body, spacing.NONE)
        self.card = CharacterCard(card.frame)
        card.body.addWidget(self.card, 1)
        info.addWidget(card, 0)
        partner = Panel("Partner", self, name="partner_panel")
        spacing.set_margins(partner.body, spacing.NONE)
        self.partner = TipText(partner.frame, wrap=True, inset=TEXT_INSET)
        self.partner.setObjectName("partner_text")
        partner.body.addWidget(self.partner, 1)
        info.addWidget(partner, 1)
        panels.addLayout(info, 1)

        gear = Panel("Equipped Memory Fragments", self, framed=False,
                     name="gear_panel")
        grid = spacing.grid(None, spacing.SET, spacing.ROWS)
        for slot, row, col in GEAR_SLOTS:
            cell = GearCell(slot, self)
            self.cells[slot] = cell
            grid.addWidget(cell, row, col)
        gear.body.addLayout(grid)
        panels.addWidget(gear, 0, Qt.AlignRight)
        return column

    # ------------------------------------------------------------ rows

    def _assigned(self, hero):
        return view.assigned_preset(self.character_preset_manager,
                                    self.preset_manager, hero)

    def _sortie(self):
        try:
            return sortie_progress.progress(
                getattr(self.optimizer, "raw_data", None))
        except Exception:                                # noqa: BLE001
            return {}

    def refresh_after_load(self):
        """A snapshot loaded: the list redrawn, unless nothing it shows
        changed."""
        try:
            signature = view.display_signature(self.optimizer)
        except Exception:                                # noqa: BLE001
            signature = None
        if signature is not None and signature == self.signature:
            return
        self.refresh_heroes()

    def refresh_heroes(self):
        """The roster, sorted, brought to the list in place; the
        combatant selected stays selected, else the first."""
        optimizer = self.optimizer
        try:
            self.signature = view.display_signature(optimizer)
        except Exception:                                # noqa: BLE001
            self.signature = None
        self.user_line.setText(view.user_line(optimizer.user_info))
        board = excursions.counts(getattr(optimizer, "raw_data", None))
        gifts = presents.counts(getattr(optimizer, "raw_data", None))
        sortie = self._sortie()
        owned, listed = view.roster(optimizer, self.show_missing.isChecked())
        rows = []
        for hero in listed:
            gear = optimizer.characters.get(hero, [])
            preset = self._assigned(hero)
            gs = view.hero_gs(gear, view.weights_for(self.preset_manager,
                                                     preset))
            rows.append(view.hero_row(
                hero, optimizer.character_info.get(hero), preset, gs,
                hero not in owned, board, sortie, gifts))
        view.sort_rows(rows, self.sort_col, self.sort_reverse)
        self.rows = {h["name"]: h for h in rows}
        table = []
        samples = {key: [] for key in view.HERO_COL_IDS}
        for h in rows:
            values, tag = view.row_cells(h)
            tone = row_colour(tag)
            table.append((h["name"], [(v, tone) for v in values]))
            for key, value in zip(view.HERO_COL_IDS, values, strict=True):
                samples[key].append(value)
        keep = self.current
        self.model.sync(table)
        self.list.fit_columns(samples)
        if rows:
            if keep not in self.rows:
                keep = rows[0]["name"]
            if self.list.selected_key() != keep:
                self.list.select_key(keep)
            else:
                self.show_details(keep)
        else:
            self.current = None

    def sort_heroes(self, column):
        if column == self.sort_col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_col = column
            self.sort_reverse = view.first_reverse(column)
        self.refresh_heroes()

    def _show_missing_toggled(self, on):
        sm = self.settings_manager
        if sm is not None:
            sm.set(view.HERO_SHOW_MISSING_KEY, bool(on))
        self.refresh_heroes()

    # ------------------------------------------------------------ detail

    def show_details(self, hero):
        """`hero`'s card, partner, preset and equipped fragments."""
        self.current = hero
        optimizer = self.optimizer
        self.name.setText(hero)
        self.preset_caption.setText(view.PRESET_ASSIGN % hero)
        self._fill_presets(self._assigned(hero))
        info = optimizer.character_info.get(hero)
        self.partner.show_text(view.partner_text(info))
        gear = optimizer.characters.get(hero, [])
        by_slot = {p.slot_num: p for p in gear}
        weights = view.weights_for(self.preset_manager, self._assigned(hero))
        bounds = {}
        for slot, cell in self.cells.items():
            piece = by_slot.get(slot)
            gs = 0.0
            if piece is not None:
                main = piece.main_stat.name if piece.main_stat else None
                if main not in bounds:
                    bounds[main] = compute_gs_bounds(weights,
                                                     exclude_stat=main)
                gs = compute_fragment_gs(piece, weights, bounds[main])
            cell.show_piece(slot, piece, gear, gs)
        values = {}
        if info is not None:
            values = view.stat_values(
                optimizer.calculate_build_stats(gear, hero), gear,
                get_character_by_name(hero).get("attribute", "Unknown"))
        self.card.show_card(view.character_card(info, gear, values),
                            info.res_id if info else None)

    def _fill_presets(self, assigned):
        pm = self.preset_manager
        names = pm.get_preset_names() if pm is not None else []
        combo = self.preset_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItems([view.DEFAULT_PRESET_LABEL, *names])
        combo.setCurrentIndex(0 if assigned is None
                              else combo.findText(assigned))
        combo.setMaxVisibleItems(max(combo.count(), 1))
        combo.blockSignals(False)

    def _preset_chosen(self, index):
        hero = self.current
        cpm = self.character_preset_manager
        if hero is None or cpm is None:
            return
        chosen = None if index <= 0 else self.preset_combo.itemText(index)
        try:
            cpm.set_preset_for(hero, chosen)
        except Exception as exc:                         # noqa: BLE001
            self.tell("Error", f"Failed to save preset assignment: {exc}",
                      QMessageBox.Critical)
            self._fill_presets(self._assigned(hero))
            return
        window = self.window_
        if window is not None and hasattr(window, "presets_changed"):
            # This list redraws through its own connection.
            window.presets_changed.emit()
        else:
            self.refresh_heroes()
