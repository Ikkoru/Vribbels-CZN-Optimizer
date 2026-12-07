"""Mockup mode: a tab, or the whole window, on canned data with no
logic behind it, so a layout can be looked at and judged before it is
wired.

    python czn_optimizer_qt.py --mockup <name> [--shot FILE] [--level SET=6]

`<name>` is one of `MOCKUPS`: `levels` (every spacing level, side by
side, for setting their numbers), `shell` (the main window, every tab a
placeholder), or a tab's key (`shell.TABS`), which shows that tab as it
stands. `--shot` renders it offscreen to a PNG instead of showing it,
so a session can look at what it built. `--level` tries a number on a
level for this run (`spacing.override`).

A mockup reads no settings and no snapshot, takes no lock and asks for
nothing: it can run beside the program.
"""

from types import SimpleNamespace

from PySide6.QtWidgets import (QCheckBox, QFrame, QLabel, QLineEdit,
                               QListWidget, QPushButton, QSpinBox, QWidget)

from views import shell

from . import spacing, theme


def _caption(level, words, parent, *more):
    """`LEVEL -- words: Npx`, then each of `more` (level, words) the
    same way, joined by "; "."""
    parts = [(level, words), *more]
    label = QLabel("; ".join(f"{lv.name} -- {w}: {lv.px}px"
                             for lv, w in parts), parent)
    label.setFont(theme.font("body"))
    return label


class LevelsPanel(QWidget):
    """Every level, each in the kind of place it is meant for. The
    throwaway panel the spacing audit is proven on, and what the
    maintainer sets the numbers by (gate G2)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("levels")
        outer = spacing.vbox(self, spacing.UNRELATED, spacing.EDGE)

        heading = QLabel("Spacing levels", self)
        heading.setFont(theme.font("heading"))
        outer.addWidget(heading)

        # Within one control: a label and its field.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.CONTROL,
                                 "a label and the field it names", self))
        row = spacing.hbox(None, spacing.CONTROL)
        row.addWidget(QLabel("Optimize for LVL", self))
        level = QSpinBox(self)
        level.setRange(1, 60)
        level.setValue(60)
        row.addWidget(level)
        row.addStretch(1)
        block.addLayout(row)
        outer.addLayout(block)

        # Items of one set, side by side: buttons, then checkboxes.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.SET, "items of one set across",
                                 self))
        for kind, texts in ((QPushButton, ("Optimize", "Cancel", "Compare")),
                            (QCheckBox, ("Slot IV", "Slot V", "Slot VI"))):
            row = spacing.hbox(None, spacing.SET)
            for text in texts:
                row.addWidget(kind(text, self))
            row.addStretch(1)
            block.addLayout(row)
        outer.addLayout(block)

        # Groups in one panel, side by side.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.GROUP, "groups side by side", self))
        row = spacing.hbox(None, spacing.GROUP)
        for names in (("ATK", "DEF", "HP"), ("CRate", "CDmg")):
            group = spacing.hbox(None, spacing.SET)
            for name in names:
                group.addWidget(QCheckBox(name, self))
            row.addLayout(group)
        row.addStretch(1)
        block.addLayout(row)
        outer.addLayout(block)

        outer.addLayout(_rows_panel(self))

        # A grid: label-field pairs.
        block = spacing.vbox(None, spacing.ROWS)
        block.addWidget(_caption(spacing.CONTROL, "a grid's columns", self,
                                 (spacing.ROWS, "its rows")))
        table = spacing.grid(None, spacing.CONTROL, spacing.ROWS)
        for r, (name, value) in enumerate((("Extra share", "20"),
                                           ("Agony share", "0"))):
            table.addWidget(QLabel(name, self), r, 0)
            field = QLineEdit(value, self)
            field.setMaximumWidth(60)
            table.addWidget(field, r, 1)
        table.setColumnStretch(2, 1)
        block.addLayout(table)
        outer.addLayout(block)

        # A list and the note under it.
        block = spacing.vbox(None, spacing.BLOCK)
        listed = QListWidget(self)
        listed.addItems(["Rei", "Nine", "Narja", "Haru"])
        listed.setMaximumHeight(90)
        block.addWidget(listed)
        note = QLabel(f"{spacing.BLOCK.name} -- a block to its note: "
                      f"{spacing.BLOCK.px}px", self)
        note.setEnabled(False)
        block.addWidget(note)
        outer.addLayout(block)
        outer.addStretch(1)


def _rows_panel(parent):
    """Rows of a set, a block to its buttons, inside a panel's edge: the
    layout, captioned, for `LevelsPanel`."""
    block = spacing.vbox(None, spacing.ROWS)
    block.addWidget(_caption(
        spacing.ROWS, "rows of a set", parent,
        (spacing.BLOCK, "to the block's buttons"),
        (spacing.EDGE, "inside the panel")))
    panel = QFrame(parent)
    panel.setObjectName("panel")
    panel.setFrameShape(QFrame.StyledPanel)
    # The rows in a column of their own, so BLOCK can be any number,
    # closer than ROWS included: `add_gap` cannot undercut a box's own
    # spacing, and raises where asked to.
    inner = spacing.vbox(panel, spacing.NONE, spacing.EDGE)
    rows = spacing.vbox(None, spacing.ROWS)
    for text in ("Force HP on Slot IV", "Force HP on Slot V",
                 "Force Ego on Slot VI"):
        rows.addWidget(QCheckBox(text, panel))
    inner.addLayout(rows)
    spacing.add_gap(inner, spacing.BLOCK)
    buttons = spacing.hbox(None, spacing.SET)
    buttons.addWidget(QPushButton("All", panel))
    buttons.addWidget(QPushButton("None", panel))
    buttons.addStretch(1)
    inner.addLayout(buttons)
    block.addWidget(panel)
    return block


class _Settings(dict):
    """A settings manager that remembers nothing past the mockup."""

    def get(self, key, default=None):
        return super().get(key, default)

    def set(self, key, value):
        self[key] = value


def canned_core():
    """What a window needs from an `AppCore` to be built and shown, and
    nothing more: an empty optimizer, no other manager, no files."""
    from optimizer import GearOptimizer
    settings = _Settings(first_launch_done=True)
    return SimpleNamespace(settings_manager=settings,
                           optimizer=GearOptimizer())


def _shell():
    from .main_window import MainWindow
    window = MainWindow(canned_core(), quiet=True)
    return window


def _tab(key):
    def build():
        from .main_window import PLACEHOLDERS
        page = PLACEHOLDERS[key](None)
        page.resize(shell.WINDOW_W, shell.WINDOW_H)
        return page
    return build


def fill_optimizer(parts):
    """The Optimizer's parts with a run's worth of canned rows: a
    combatant picked, a few sets and shares, Order Mode off, a build
    selected. Nothing here is read from a snapshot."""
    from game_data import CHARACTERS
    from views import optimizer as view
    names = sorted({c["name"] for c in CHARACTERS.values()
                    if isinstance(c, dict) and c.get("name")
                    and not c["name"].isdigit()})[:44]
    current = "Renoa" if "Renoa" in names else names[0]
    parts.combatant.set_names(names, current)
    parts.combatant.set_level(None)
    parts.combatant.preset.setText(view.preset_text("Crit DPS"))
    parts.filters.set_loaded(799)
    parts.filters.load(4, True)
    parts.important.load({"extra_pct": 20, "dot_pct": 0, "fracture_pct": 35,
                          "atk_def_split": 0, "shielding_healing_weight": 10,
                          "force_main": {"slot6_ego": True}})
    parts.have.load({"ATK": 1800, "CRate": 50.0, "CDmg": 150.0})
    parts.have.set_p7(True, False)
    sets = [r["id"] for r in view.set_rows()]
    parts.sets.load({"max_flex_slots": 2, "sets_selected": sets[:3],
                     "set_effect_pcts": {str(s): 60 for s in sets[:2]}})
    rows = []
    for index, name in enumerate(names):
        rows.append((name, index % 3 != 1, view.name_colour(name),
                     "kept" if name == current else "plain"))
    parts.exclude.show_names(rows)
    current_stats = {"ATK": 1702, "DEF": 412, "HP": 3315, "CRate": 41.5,
                     "CDmg": 142.0, "Element%": 24.0, "Extra DMG%": 8.4,
                     "DoT%": 0.0, "Ego": 12, "_inner_atk": 1650,
                     "_inner_def": 400, "_inner_hp": 3220, "_hal_crate": 41.5,
                     "_hal_cdmg": 142.0, "_hal_extra": 8.4, "_hal_dot": 0.0,
                     "_hal_ego": 12}
    new_stats = dict(current_stats, ATK=1874, CRate=52.5, CDmg=163.4,
                     HP=3102, _inner_atk=1820, _hal_crate=52.5,
                     _hal_cdmg=150.4, **{"Extra DMG%": 12.6})
    parts.stats.table.set_rows([plain for plain, _cond in view.stats_compare(
        current_stats, new_stats)])
    builds = []
    for index in range(30):
        score = 100.0 - index * 0.7
        builds.append(((f"{score:.1f}" + (" (E)" if index == 7 else ""),
                        ("Conqueror's Aspect + Tetra's Authority" if index % 2
                         else "Battlefield Evolution + 2 Flex"),
                        str(1874 - index * 9), str(3102 + index * 11),
                        str(412 - index), f"{52.5 - index * 0.3:.1f}",
                        f"{163.4 - index * 0.8:.1f}", "24.0",
                        f"{12.6 - index * 0.1:.1f}", "0.0", "12"), None))
    parts.results.table.set_rows(builds, keep=0)
    parts.results.set_status("Done in 4.2s! 1,000,000 builds compared "
                             "(slots 10×10×10×10×10×10)")
    owner = names[3]
    parts.detail.table.set_rows([
        (("I Shock", "Battlefield Evolution", "ATK Flat 120", "15",
          "Crit% 8.1%", "CDMG% 10.4%", "ATK% 5.2%", "Ego 6", "84", current),
         view.OWN_FRAGMENT_TAG),
        (("II Suppression", "Battlefield Evolution", "DEF Flat 72", "15",
          "Crit% 5.4%", "ATK% 9.6%", "HP Flat 90", "Extra% 4.2%", "71",
          owner), "r4"),
        (("III Denial", "Battlefield Evolution", "HP Flat 480", "12",
          "CDMG% 15.6%", "ATK Flat 31", "Crit% 2.7%", "-", "66-88",
          owner), "r4"),
        (("IV Ideal", "Battlefield Evolution", "Crit% 28.8%", "15",
          "ATK% 4.6%", "CDMG% 5.2%", "Ego 9", "DEF% 4.4%", "79", current),
         view.OWN_FRAGMENT_TAG),
        (("V Desire", "Tetra's Authority", "Passion% 24.0%", "15",
          "Crit% 5.4%", "CDMG% 10.4%", "ATK Flat 18", "HP% 4.8%", "77",
          ""), "r4"),
        (("VI Imagination", "Tetra's Authority", "ATK% 28.8%", "9",
          "CDMG% 5.2%", "Crit% 2.7%", "-", "-", "40-81", "(deleted)"),
         "r3"),
    ])


def _optimizer(arrangement):
    def build():
        from views import shell as views_shell
        from .optimizer_layouts import ARRANGEMENTS
        from .optimizer_panels import Parts
        page = QWidget()
        page.setObjectName(f"optimizer_{arrangement}")
        parts = Parts(page)
        ARRANGEMENTS[arrangement](parts, page)
        fill_optimizer(parts)
        page.parts = parts
        # The tab's room in the default window: its size less the tab
        # strip's height.
        page.resize(views_shell.WINDOW_W, views_shell.WINDOW_H - 24)
        return page
    return build


MOCKUPS = {"levels": LevelsPanel, "shell": _shell}
MOCKUPS.update({key: _tab(key) for key, _title in shell.TABS})
MOCKUPS.update({f"optimizer_{name}": _optimizer(name)
                for name in ("classic", "pages", "stacked")})


def build(name):
    """The mockup `name`'s top widget, not shown yet."""
    return MOCKUPS[name]()


def shoot(widget, path):
    """`widget` laid out and rendered to the PNG at `path`. Returns
    whether it was written."""
    from PySide6.QtWidgets import QApplication
    widget.show()
    # More than once: a part that sizes itself after a layout (a list
    # as tall as its rows) asks for another layout pass.
    for _pass in range(4):
        QApplication.processEvents()
    return widget.grab().save(str(path), "PNG")
