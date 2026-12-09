"""Where the Optimizer tab's parts sit (`optimizer_panels.Parts`).

Each arrangement lays every part into a page. The tab is built with
`CHOSEN`; the others stay as mockups (`--mockup optimizer_<name>`), so
the choice can be looked at again in the running program.

- `classic`: as the Tk tab has it. A run bar across the top (the
  combatant and level fields under their captions, Start and Stop on
  their row, the help, the filters); Stats
  Comparison, then the settings column, then Exclude over Results;
  Selected Build under the first two.
- `pages`: what is set on the left, what comes out on the right. The
  settings are three pages of one panel (Scoring, Sets, Exclude), with
  Stats Comparison and the filters under them; Results over Selected
  Build take the rest of the width.
- `stacked`: every setting in one strip across the top, under the run
  bar; Stats Comparison, Results and Selected Build below it.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTabWidget, QWidget

from . import spacing


def _run_bar(parts, help_beside=True):
    """The picker, the run buttons, the help and the filters, in a row."""
    row = spacing.hbox(None, spacing.GROUP)
    parts.combatant.beside_fields(parts.buttons)
    row.addWidget(parts.combatant, 0, Qt.AlignTop)
    if help_beside:
        row.addWidget(parts.help, 1)
    else:
        row.addStretch(1)
    row.addWidget(parts.filters, 0, Qt.AlignTop)
    return row


def _settings_pair(parts):
    pair = spacing.hbox(None, spacing.GROUP)
    pair.addWidget(parts.important, 0)
    pair.addWidget(parts.have, 1)
    return pair


def _top(layout, widget):
    """`widget` at the top of a column, the slack under it."""
    column = spacing.vbox(None, spacing.NONE)
    column.addWidget(widget)
    column.addStretch(1)
    layout.addLayout(column, 0)
    return column


def classic(parts, page):
    outer = spacing.vbox(page, spacing.UNRELATED, spacing.EDGE)
    outer.addLayout(_run_bar(parts))
    body = spacing.grid(None, spacing.GROUP, spacing.UNRELATED)
    left = spacing.vbox(None, spacing.NONE)
    left.addWidget(parts.stats)
    left.addStretch(1)
    body.addLayout(left, 0, 0)
    middle = spacing.vbox(None, spacing.UNRELATED)
    middle.addWidget(parts.element)
    middle.addLayout(_settings_pair(parts))
    middle.addWidget(parts.sets)
    middle.addStretch(1)
    body.addLayout(middle, 0, 1)
    right = spacing.vbox(None, spacing.UNRELATED)
    right.addWidget(parts.exclude)
    right.addWidget(parts.results, 1)
    body.addLayout(right, 0, 2, 2, 1)
    # Selected Build sits at the tab's foot on purpose, the slack above
    # it: the maintainer keeps it bottom-left.
    body.addWidget(parts.detail, 1, 0, 1, 2)
    body.setColumnStretch(2, 1)
    body.setRowStretch(0, 1)
    outer.addLayout(body, 1)
    return page


def _page(tabs, title, *contents):
    """A page of `tabs` holding `contents` from its top."""
    holder = QWidget()
    holder.setObjectName(f"page_{title.lower()}")
    column = spacing.vbox(holder, spacing.UNRELATED, spacing.EDGE)
    for item in contents:
        if isinstance(item, QWidget):
            column.addWidget(item)
        else:
            column.addLayout(item)
    column.addStretch(1)
    tabs.addTab(holder, title)
    return holder


def pages(parts, page):
    outer = spacing.hbox(page, spacing.GROUP, spacing.EDGE)
    left = spacing.vbox(None, spacing.UNRELATED)
    run = spacing.hbox(None, spacing.GROUP)
    parts.combatant.beside_fields(parts.buttons)
    run.addWidget(parts.combatant, 0, Qt.AlignTop)
    run.addStretch(1)
    left.addLayout(run)
    left.addWidget(parts.element)
    tabs = QTabWidget(page)
    tabs.setObjectName("settings_pages")
    tabs.setDocumentMode(True)
    _page(tabs, "Scoring", _settings_pair(parts))
    _page(tabs, "Sets", parts.sets)
    _page(tabs, "Exclude", parts.exclude)
    left.addWidget(tabs)
    lower = spacing.hbox(None, spacing.GROUP)
    _top(lower, parts.stats)
    notes = spacing.vbox(None, spacing.UNRELATED)
    notes.addWidget(parts.filters, 0, Qt.AlignLeft)
    notes.addWidget(parts.help)
    notes.addStretch(1)
    lower.addLayout(notes, 1)
    left.addLayout(lower, 1)
    outer.addLayout(left, 0)
    right = spacing.vbox(None, spacing.UNRELATED)
    right.addWidget(parts.results, 1)
    right.addWidget(parts.detail)
    outer.addLayout(right, 1)
    page.settings_pages = tabs
    return page


def stacked(parts, page):
    outer = spacing.vbox(page, spacing.UNRELATED, spacing.EDGE)
    outer.addLayout(_run_bar(parts))
    strip = spacing.hbox(None, spacing.GROUP)
    strip.addWidget(parts.element, 0)
    strip.addWidget(parts.important, 0)
    strip.addWidget(parts.have, 0)
    strip.addWidget(parts.sets, 0)
    parts.exclude.two_rows()
    strip.addWidget(parts.exclude, 1)
    outer.addLayout(strip)
    below = spacing.hbox(None, spacing.GROUP)
    _top(below, parts.stats)
    right = spacing.vbox(None, spacing.UNRELATED)
    right.addWidget(parts.results, 1)
    right.addWidget(parts.detail)
    below.addLayout(right, 1)
    outer.addLayout(below, 1)
    return page


ARRANGEMENTS = {"classic": classic, "pages": pages, "stacked": stacked}
CHOSEN = "classic"
