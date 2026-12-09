"""The Qt Stats & Gacha History tab, built in a window over a copy of the
settings and the newest snapshot, at the default size, offscreen, at
every UI scale.

**The Tk tab's assertions, by name** (`check_tabs_build`):
`_gacha_history_draws_its_rows` with `_gacha_overall_fits`,
`_standings_lists_fit`, `_rift_divisions_take_their_colours` and
`_offensive_stars_carry_their_tip`. The history is one of their own, in
the scratch folder, never the maintainer's; the standings are hand-made
(`check_tabs_build._standings`).

Left out, with the Tk tab's measures they hold: the spacer columns'
widths (the Qt lists space their columns by the shared cell slack) and
the spacing registry's titles and row words (the Qt audit reads the
layouts, not the words).

**What the Qt tab adds**: nothing is read until the tab is first shown,
and an export imports back with nothing new.
"""

import tempfile

from ._harness import add_source_to_path, note
from ._qt_harness import in_qt, pump, rect, require_qt, scratch_data

NAME = "the Qt Stats & Gacha History tab"

SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

_SAID = []


def _settle():
    """Run the event loop until the nested layouts have caught up: a
    list sized while laid out asks its panel, which asks the pair, each
    in an event of its own."""
    for _ in range(20):
        pump()


def _build(work):
    import shutil
    from pathlib import Path

    from app_core import AppCore
    from ui_qt.main_window import MainWindow
    from views import shell

    from ._harness import newest_snapshot

    data, defaults = scratch_data(work)
    core = AppCore(data, defaults)
    newest = newest_snapshot()
    if newest is not None:
        copy = Path(work) / Path(newest).name
        shutil.copyfile(newest, copy)
        core.load(str(copy))
    window = MainWindow(core, quiet=True)
    window.show()
    window.resize(shell.WINDOW_W, shell.WINDOW_H)
    _settle()
    return window


def _show(window):
    window.tabs.setCurrentWidget(window.slots["gacha"].holder)
    _settle()
    return window.tab("gacha")


def _write_history(folder):
    """A history of a Combatant and a Partner rate-up and a Card Skin
    Pack, the check_tabs_build one: both rate-ups behind, the
    Combatant's last read long enough ago to be urgent."""
    import json
    import time
    from datetime import datetime

    import gacha_history as gh
    from game_data import from_client

    banner = "gacha_pickup_combatant_990002"
    partner_banner = "gacha_pickup_supporter_990021"
    five, four, three, nobody = 990002, 990011, 990021, 990099
    record = {"id": "1", "gacha_id": banner, "createAt": "1000",
              "reward": json.dumps([three, four, five, nobody])}
    partner_record = {"id": "2", "gacha_id": partner_banner,
                      "createAt": "1000", "reward": json.dumps([three])}
    by_rarity = {skin[1]: res_id for res_id, skin
                 in sorted(from_client.CARD_SKINS.items())}
    skin_record = {"id": "91", "createAt": "1000", "count": 3,
                   "card_skin_package_id": next(iter(
                       from_client.CARD_SKIN_PACKS)),
                   "reward": json.dumps([by_rarity["COMMON"],
                                         by_rarity["RARE"],
                                         by_rarity["SUPER_RARE"]]),
                   "dup": "[0,0,0]"}
    rates = {"pools": {"ssr_rate_up_success_pool_ids":
                       ["pickup_c_1_rateup_ssr_c_%d" % five],
                       "sr_combatant_pool_ids":
                       ["pickup_c_1_sr_c_%d" % four],
                       "r_pool_ids": ["general_r_s_%d" % three]}}
    now = time.time()

    def days_ago(days):
        return datetime.fromtimestamp(now - days * 86400).isoformat(
            timespec="seconds")

    def pity(pool):
        return {"res_id": "gacha_pity_" + pool, "pity_ssr_count": 1,
                "createAt": "1", "updateAt": str(int(now))}

    folder.mkdir(parents=True, exist_ok=True)
    (folder / gh.CAPTURED).write_text(json.dumps({
        "kind": gh.STORE_KIND, "records": [record, partner_record],
        "rates": {banner: rates},
        "pity": {"gacha_pity_pickup_combatant": pity("pickup_combatant"),
                 "gacha_pity_pickup_supporter": pity("pickup_supporter")},
        "read": {banner: days_ago(gh.URGENT_AFTER_DAYS + 1),
                 partner_banner: days_ago(1)},
        "skin_records": [skin_record], "skin_read": days_ago(1)}),
        encoding="utf-8")


def _tones(model):
    from PySide6.QtCore import Qt
    out = []
    for row in range(model.rowCount()):
        tone = model.data(model.index(row, 0), Qt.ForegroundRole)
        out.append(tone.name().lower() if tone is not None else None)
    return out


def _named(tone):
    from ui_qt.widgets import colour
    return colour(tone).name().lower()


# ------------------------------------------------------------ the checks

def _nothing_read_until_shown(window, tab_unused):
    """Built and never shown, the tab has read nothing; shown, it has."""
    out = []
    tab = window.build_tab("gacha")
    if tab.loaded or tab.history is not None:
        out.append("the tab read the history before it was ever shown: "
                   "the luck figures cost every launch that never opens "
                   "it")
    _show(window)
    if not tab.loaded:
        out.append("shown, the tab has still read nothing")
    return out


def _gacha_history_draws_its_rows(window, tab):
    """The tab draws what its folder holds, by rarity: a unit nobody
    knows the rarity of LOUDLY, the 5-star filter nothing else, and a
    banner behind in its warning's colour with its line showing."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QStyleOptionViewItem

    import gacha_history as gh
    from game_data.constants import RARITY_COLORS
    from views.gacha_history import BEHIND_NOTE, FILTERS, URGENT_NOTE

    out = []
    tab.refresh()
    model = tab.summary_model
    rows = list(model.keys)
    want = {"pickup_combatant": ("red", tab.urgent_label, URGENT_NOTE),
            "pickup_supporter": ("orange", tab.behind_label, BEHIND_NOTE)}
    if sorted(rows[:-1]) != sorted(want) or rows[-1:] != [gh.SKIN_POOL]:
        out.append(f"the banner list holds {rows} for a history of a "
                   f"Combatant and a Partner rate-up and a Card Skin Pack, "
                   f"the packs last")
    else:
        tones = dict(zip(rows, _tones(model), strict=True))
        for row, (tone, line, words) in want.items():
            if tones[row] != _named(tone) or line.text() != words \
                    or not line.isVisibleTo(tab):
                out.append(
                    f"{row}, behind and last read "
                    f"{'over' if tone == 'red' else 'under'} "
                    f"{gh.URGENT_AFTER_DAYS} days ago, is drawn in "
                    f"{tones[row]} with the status line {line.text()!r} "
                    f"(shown: {line.isVisibleTo(tab)}). The row's colour "
                    f"and its line are the only sign its records need "
                    f"reading again before the game forgets them.")
        # A selected row keeps its colour: the delegate gives the
        # highlighted text the row's own.
        index = model.index(rows.index("pickup_combatant"), 0)
        option = QStyleOptionViewItem()
        tab.summary.itemDelegate().initStyleOption(option, index)
        kept = option.palette.color(QPalette.HighlightedText).name().lower()
        if kept != _named("red"):
            out.append(f"a selected urgent row's text is drawn in {kept}, "
                       f"not its red: picking a row loses its warning")
    pulls = _tones(tab.pulls_model)
    stars = [_named(RARITY_COLORS[s]) for s in (5, 4, 3)]
    if pulls != [_named("red")] + stars:
        out.append(f"the pulls list draws {pulls}, newest first, where "
                   f"the unknown unit's red then the 5-, 4- and 3-star "
                   f"colours {stars} belong. A unit of unknown rarity has "
                   f"to stand out, not pass as a 3-star.")
    if _named("red") in stars:
        out.append("pulls of unknown rarity are drawn in a rarity's own "
                   "colour -- they read as that rarity")
    tab.filter.setCurrentIndex(len(FILTERS) - 1)
    try:
        shown = [tab.pulls_model.data(tab.pulls_model.index(r, 2),
                                      Qt.DisplayRole)
                 for r in range(tab.pulls_model.rowCount())]
        if shown != ["5★"]:
            out.append(f"the 5-star-only filter shows {shown}; it must "
                       f"show the 5-stars and nothing else")
    finally:
        tab.filter.setCurrentIndex(0)
    out.extend(_gacha_overall_fits(window, tab))
    return out


def _gacha_overall_fits(window, tab):
    """The Overall Gacha Stats sheet shows all it holds, in two columns:
    the Prism Module's records on the first lines, the Card Skin Packs'
    ending on the last, starting its measured width short of the sheet's
    room or past the first column's reserved record. A first-column
    record's ties are cut to end short of the second column, the oldest
    kept and `SET_NAMES` at least; a second-column record's never are.
    No field reaches the next one's start. A wider window lays the sheet
    out again."""
    from datetime import datetime
    from itertools import pairwise

    import gacha_history as gh
    from ui_qt.gacha_tab import sheet_gaps
    from views import gacha_sheet as gs
    from views.gacha_history import (OVERALL_TITLE, PRISM_ONLY, SKINS_ONLY,
                                     STREAK, WITH_PRISM, WITH_SKINS,
                                     WITHOUT_PRISM, _units)
    from views import shell

    out = []
    sheet = tab.sheet
    pulls = [pull for pool in tab.history.ordered() for pull in pool.pulls]
    units = {pull.res_id: pull for pull in pulls}
    if len(units) < 3:
        return ["the test history has too few units for a three-unit "
                "streak"]
    tab.history.overall.streak = [gh.Standout(3, list(units.values())[:3])]
    day = 86400
    first = pulls[0]
    ties = [gh.Standout(1, [gh.Pull(res_id=first.res_id, at=1000 + i * day,
                                    number=i)]) for i in range(40)]
    tab.history.overall.fastest = ties
    tab.history.overall.prism_fastest = ties
    tab._fill_overall()
    _settle()
    if sheet.width() != tab.banners.width():
        out.append(f"the {OVERALL_TITLE} sheet is {sheet.width()}px wide "
                   f"beside a Banners list {tab.banners.width()}px wide: "
                   f"it keeps to that list's column")
    fonts, gaps = sheet.fonts(), sheet_gaps()
    lines = sheet.lines
    texts = [[text for _x, text, _k in line] for line in lines]
    last = len(lines) - 1
    streak = STREAK % gh.STREAK_PULLS

    def starts_of(n, name):
        return next((x for x, text, _k in lines[n] if text == name), None)

    prism = next((n for n, t in enumerate(texts) if PRISM_ONLY in t[1:]),
                 None)
    skins = next((n for n, t in enumerate(texts) if SKINS_ONLY in t[1:]),
                 None)
    if texts[last].count(streak) != 2 or prism != 0 or skins != last - 3:
        out.append(f"the sheet's second column starts its {PRISM_ONLY} "
                   f"records on line {prism} and its {SKINS_ONLY} records "
                   f"on line {skins} of {last}: the first line, and "
                   f"ending on the last, {streak!r} on both.")
        return out
    second = sheet.second_column()
    stops = sheet.layout_.stops
    names = sorted(gs.combatant_names(), key=fonts.plain,
                   reverse=True)[:gs.SET_NAMES]
    want = sheet.width() - sheet.right_width()
    if len(stops) > 2 * gs.SET_NAMES:
        held = stops[2 * gs.SET_NAMES] + fonts.plain(gs.WIDEST_DATE)
        want = max(want, held + gaps.beside)
    else:
        out.append(f"the sheet has {len(stops)} stops: the room of "
                   f"{gs.SET_NAMES} ties takes {2 * gs.SET_NAMES + 1}")
    at = {starts_of(prism, PRISM_ONLY), starts_of(skins, SKINS_ONLY)}
    if at != {want} or second != want:
        out.append(f"the sheet's second column starts at {sorted(at)}px, "
                   f"not {want}: its measured width short of the room, or "
                   f"past the first column's reserved ties")
    bold_of = {gs.BOLD: fonts.bold, gs.NOTE: fonts.plain,
               gs.PLAIN: fonts.plain}
    # A line's first-column fields are its first part's, wherever they
    # end up: a tie run on past the cut lands under the second column.
    from views.gacha_history import _left
    left_counts = [len(gs.fields(_left(row))) for row in sheet.fitted]
    for n, line in enumerate(lines):
        own = line[:left_counts[n]]
        x, text, kind = own[-1]
        end = x + bold_of[kind](text)
        if end + gaps.beside > second:
            out.append(f"line {n} ends its first column at {end}px, under "
                       f"the second column at {second}: its ties are cut "
                       f"to end {gaps.beside} short of it")
        for (x0, t0, k0), (x1, _t1, _k1) in pairwise(line):
            if x0 + bold_of[k0](t0) > x1:
                out.append(f"line {n}: {t0!r} ends at "
                           f"{x0 + bold_of[k0](t0)}px, past the next "
                           f"field's start at {x1}")
    fastest = next(n for n, t in enumerate(texts)
                   if t[0] == "Fastest 5★")
    row = [text for _x, text, _k in lines[fastest][:left_counts[fastest]]]
    dates = row[3::2]
    oldest = [datetime.fromtimestamp(1000 + i * day).strftime("%Y-%m-%d")
              for i in range(40)]
    xs = [x for x, _t, _k in lines[fastest][:left_counts[fastest]]]
    more = (xs[-1] + fonts.plain(row[-1]) + gaps.tie_to_tie
            + fonts.plain(row[2]) + gaps.units_to_date
            + fonts.plain(row[-1]))
    if len(dates) < gs.SET_NAMES or dates != oldest[:len(dates)] \
            or more + gaps.beside <= second:
        out.append(f"forty tied fastest 5-stars show the dates {dates}: as "
                   f"many as fit, {gs.SET_NAMES} at least, oldest first")
    right = [text for x, text, _k in lines[prism + 1] if x >= second]
    if len(right[3::2]) != 40:
        out.append(f"forty tied {PRISM_ONLY} fastest 5-stars show "
                   f"{len(right[3::2])} dates: the second column's ties are "
                   f"never cut, the room clipping them")
    # Each tie's units have the room of one of the longest names.
    for label, xs in (("first", [0] + list(stops)),
                      ("second", [x for x, _t, _k in lines[prism + 1]])):
        base = 2 if label == "first" else next(
            i for i, x in enumerate(xs) if x >= second) + 2
        for k, name in enumerate(names):
            units_at = base + 2 * k
            room = fonts.plain(name) + gaps.units_to_date
            got = (xs[units_at + 1] - xs[units_at]
                   if units_at + 1 < len(xs) else None)
            if got is None or got < room:
                out.append(f"the {label} column's tie {k + 1} has units "
                           f"{got}px to their date: the room of {name!r}, "
                           f"{room}")
    heads = [text for x, text, kind in lines[0] if kind == gs.BOLD]
    if heads != [WITHOUT_PRISM, WITH_PRISM, WITH_SKINS, PRISM_ONLY]:
        out.append(f"the sheet's first line's headings read {heads}")
    height = sheet.tops[-1] + sheet.line_height()
    if sheet.height() != height:
        out.append(f"the sheet is {sheet.height()}px tall and its lines "
                   f"take {height}: the last rows are clipped or a gap "
                   f"hangs under them")
    # A wider window widens the Banners list and the sheet follows,
    # its second column its measured width short of the new room.
    window.resize(shell.WINDOW_W + 300, shell.WINDOW_H)
    _settle()
    try:
        if sheet.width() != tab.banners.width() or \
                sheet.second_column() != sheet.width() - sheet.right_width():
            out.append(f"300px wider, the sheet is {sheet.width()}px beside "
                       f"a Banners list of {tab.banners.width()}, its second "
                       f"column at {sheet.second_column()}, not "
                       f"{sheet.width() - sheet.right_width()}")
    finally:
        window.resize(shell.WINDOW_W, shell.WINDOW_H)
        _settle()
    a, b = list(units.values())[:2]
    got = _units([a, b, a])
    want_units = "%s x2, %s" % (gh.unit_name(a.res_id),
                                gh.unit_name(b.res_id))
    if got != want_units:
        out.append(f"a streak of A, B, A names its units {got!r}, not "
                   f"{want_units!r}")
    tab.refresh()
    return out


def _standings_lists_fit(window, tab):
    """Every season read, newest first, fitting the room: the Great
    Rift's list in the Banners list's column; the Offensive's and the
    Sortie's at the window's foot, tops level, under the banners while
    both fit there whole, else across the whole tab, sharing it so each
    shows as many seasons as the other. A list past its room scrolls,
    the newest in view; one with nothing read shows one empty column."""
    import gacha_history as gh
    import stats_history as sh
    from ui_qt import spacing
    from ui_qt.gacha_tab import BANNER_ROWS
    from views.gacha_history import (NO_VALUE, OFFENSIVE_TITLE,
                                     OVERALL_TITLE, RIFT_TITLE,
                                     SORTIE_TITLE)

    from .check_tabs_build import STANDINGS_SEASONS, _standings

    out = []
    lists = ((SORTIE_TITLE, tab.sortie_list, sh.sortie_table),
             (RIFT_TITLE, tab.rift_list, sh.rift_table),
             (OFFENSIVE_TITLE, tab.offensive_list, sh.offensive_table))
    optimizer = tab.optimizer
    saved = getattr(optimizer, "raw_data", None), tab.stats
    families = len(tab._shown_pools())

    def shown(parts):
        data, labels = parts.data.model(), parts.labels.model()
        heads = [c[1] for c in data.columns]
        rows = [[labels.keys[n]] + data.texts(n) for n in range(len(data.keys))]
        return heads, rows

    def bottom(widget):
        r = rect(widget)
        return r[1] + r[3]

    def right_of(widget):
        r = rect(widget)
        return r[0] + r[2]

    try:
        optimizer.raw_data, tab.stats = {}, None
        tab._fill_standings()
        _settle()
        for title, parts, _table in lists:
            heads, rows = shown(parts)
            if heads != [NO_VALUE] or any(r[1:] != [NO_VALUE] for r in rows):
                out.append(f"the {title} list with nothing read shows "
                           f"{heads} over {rows}; one {NO_VALUE!r} column")
            if parts.data.width() != parts.data.natural_width():
                out.append(f"with nothing read the {title} list's seasons "
                           f"are {parts.data.width()}px wide across "
                           f"{parts.data.natural_width()}px of columns")
        summary, pulls = tab.summary, tab.pulls
        if summary.viewport().width() <= sum(summary.widths) or \
                pulls.width() != pulls.sizeHint().width():
            out.append(f"in a default-sized window the Banners list is "
                       f"{summary.viewport().width()}px across columns of "
                       f"{sum(summary.widths)}, the Pulls list "
                       f"{pulls.width()}px where it asks for "
                       f"{pulls.sizeHint().width()}: the width both leave "
                       f"is the Banners list's")
        if tab.wide or bottom(tab.pulls_panel) < bottom(tab.pair):
            out.append(f"with nothing read the pulls list ends at "
                       f"{bottom(tab.pulls_panel)}, above the pair's foot "
                       f"at {bottom(tab.pair)}: while the pair fits under "
                       f"the banners, the pulls list runs to the foot")
        raw = _standings(STANDINGS_SEASONS)
        optimizer.raw_data = raw
        tab._show_banner_rows(len(gh.POOL_ORDER))
        tab._fill_standings()
        _settle()
        for title, parts, table in lists:
            rows, columns = table(raw, None)
            heads, drawn = shown(parts)
            want = [[name] + [cells[n] or NO_VALUE for _h, cells in columns]
                    for n, name in enumerate(rows)]
            if heads != [h for h, _cells in columns] or drawn != want:
                out.append(f"the {title} list draws {heads} over {drawn}, "
                           f"not its table's {[h for h, _c in columns]} "
                           f"over {want}: every season, newest first")
        if summary.rows_shown != BANNER_ROWS or summary.height() != \
                summary.sizeHint().height():
            out.append(f"with every banner family listed the Banners list "
                       f"shows {summary.rows_shown} rows at "
                       f"{summary.height()}px: {BANNER_ROWS}, scrolling "
                       f"past them, or the standings run off the window")
        if right_of(tab.rift_list.data) > right_of(tab.banners):
            out.append(f"past its room the {RIFT_TITLE} list ends at "
                       f"{right_of(tab.rift_list.data)}, past the Banners "
                       f"list's {right_of(tab.banners)}")
        offensive, sortie = tab.offensive_list, tab.sortie_list
        if not tab.wide or right_of(sortie) != right_of(tab.pulls_panel):
            out.append(f"with both lists past the banners' room, the pair "
                       f"ends at {right_of(sortie)}, the pulls list at "
                       f"{right_of(tab.pulls_panel)}: between them they "
                       f"take the whole width")
        if bottom(tab.pulls_panel) > rect(offensive)[1]:
            out.append(f"the pulls list ends at {bottom(tab.pulls_panel)}, "
                       f"past the {OFFENSIVE_TITLE} list's top at "
                       f"{rect(offensive)[1]}")
        foot = bottom(tab) - spacing.EDGE.px
        if bottom(tab.pair) != foot or rect(sortie)[1] != rect(offensive)[1]:
            out.append(f"the pair's tops are at {rect(offensive)[1]} and "
                       f"{rect(sortie)[1]}, its foot at {bottom(tab.pair)} "
                       f"where the tab's is {foot}: at the foot, tops level")
        counts = []
        for parts in (offensive, sortie):
            per = parts.data.natural_width() / parts.season_count()
            counts.append(parts.data.width() / per)
        if abs(counts[0] - counts[1]) > 1:
            out.append(f"the {OFFENSIVE_TITLE} list shows {counts[0]:.1f} "
                       f"seasons and the {SORTIE_TITLE} list "
                       f"{counts[1]:.1f}: each shows as many as the other")
        # Not cut short: each panel at least as tall as it asks to be,
        # and inside the tab.
        foot_line = bottom(tab)
        for title, panel in (("Banners", tab.banners),
                             (OVERALL_TITLE, tab.overall),
                             (RIFT_TITLE, tab.rift_list),
                             (OFFENSIVE_TITLE, offensive),
                             (SORTIE_TITLE, sortie)):
            short = max(panel.minimumSizeHint().height() - panel.height(),
                        bottom(panel) - foot_line)
            if short > 0:
                out.append(f"the {title} panel is cut {short}px short in a "
                           f"default-sized window")
        for title, parts, _table in lists:
            bar = parts.data.horizontalScrollBar()
            if not parts.scrolls():
                out.append(f"the {title} list holds {STANDINGS_SEASONS} "
                           f"seasons without scrolling; the test no longer "
                           f"reaches its edge")
            elif not bar.isVisible() or bar.value() != 0:
                out.append(f"the {title} list past its room shows its "
                           f"scrollbar: {bar.isVisible()}, at {bar.value()}; "
                           f"it scrolls, opening on the newest season")
            if parts.data.height() != parts.labels.height() + (
                    bar.sizeHint().height() if parts.scrolls() else 0):
                out.append(f"the {title} list's seasons are "
                           f"{parts.data.height()}px tall beside names of "
                           f"{parts.labels.height()}: their rows out of line")
    finally:
        optimizer.raw_data, tab.stats = saved
        tab._show_banner_rows(families)
        tab._fill_standings()
        _settle()
    return out


def _rift_divisions_take_their_colours(window, tab):
    """Each Great Rift division's row is drawn in that division's colour,
    its name and its seasons alike, and no other row is."""
    import stats_history as sh
    from PySide6.QtCore import Qt
    from views.gacha_history import DIVISION_COLOURS

    from .check_tabs_build import _standings

    out = []
    named = set(sh.RIFT_DIVISION_ROWS.values())
    if named != set(DIVISION_COLOURS):
        out.append(f"the Great Rift's division rows name {sorted(named)} "
                   f"and their colours {sorted(DIVISION_COLOURS)}")
    optimizer = tab.optimizer
    saved = getattr(optimizer, "raw_data", None), tab.stats
    try:
        optimizer.raw_data, tab.stats = _standings(2), None
        tab._fill_standings()
        parts = tab.rift_list
        seen = set()
        labels, data = parts.labels.model(), parts.data.model()
        for row, name in enumerate(labels.keys):
            division = sh.RIFT_DIVISION_ROWS.get(name)
            want = DIVISION_COLOURS[division].lower() if division else None
            for model, which in ((labels, "name"), (data, "seasons")):
                for column in range(model.columnCount()):
                    tone = model.data(model.index(row, column),
                                      Qt.ForegroundRole)
                    got = tone.name().lower() if tone is not None else None
                    if got != want:
                        out.append(f"the Great Rift row {name!r}'s {which} "
                                   f"are drawn in {got}, not {want}")
                        break
            if division:
                seen.add(division)
        if seen != named:
            out.append(f"the Great Rift list drew division rows for "
                       f"{sorted(seen)}, not all of {sorted(named)}")
    finally:
        optimizer.raw_data, tab.stats = saved
        tab._fill_standings()
    return out


def _offensive_stars_carry_their_tip(window, tab):
    """The Full-Scale Offensive list's first Score row is underlined and
    tips the score each star asks for; no other row does. Hovered, it
    turns the pointer and arms the tip; left, it puts both back."""
    import stats_history as sh
    from PySide6.QtCore import Qt
    from ui_qt.tips import TIPS
    from ui_qt.widgets import TIP_CURSOR
    from views.gacha_history import ROW_TIPS

    out = []
    parts = tab.offensive_list
    model = parts.labels.model()
    tipped = sorted(name for row, name in enumerate(model.keys)
                    if model.data(model.index(row, 0), Qt.FontRole)
                    is not None
                    and model.data(model.index(row, 0),
                                   Qt.FontRole).underline())
    if tipped != sorted(set(ROW_TIPS) & set(model.keys)) or not tipped:
        return [f"the Full-Scale Offensive rows underlined for a tip are "
                f"{tipped}, not the ones ROW_TIPS names, {sorted(ROW_TIPS)}, "
                f"among {model.keys}"]
    tip = ROW_TIPS[tipped[0]]
    for stars, score in sh.OFFENSIVE_STAR_SCORES:
        line = "%s %s Score" % (sh.STARS % stars, format(score, ","))
        if line not in tip.splitlines():
            out.append(f"the {tipped[0]} tip lacks {line!r}: {tip!r}")
    row = model.keys.index(tipped[0])
    y = parts.labels.rowViewportPosition(row) + 1
    viewport = parts.labels.viewport()
    try:
        parts.row_tip(y)
        hovered = (viewport.cursor().shape() == TIP_CURSOR,
                   TIPS.owner is viewport and TIPS.text == tip)
        parts.row_tip(None)
        left = (viewport.cursor().shape() == TIP_CURSOR,
                TIPS.owner is viewport)
        other = parts.labels.rowViewportPosition(0) + 1
        parts.row_tip(other)
        plain = TIPS.owner is viewport
    finally:
        TIPS.hide()
    if hovered != (True, True) or left != (False, False) or plain:
        out.append(f"hovering {tipped[0]} gives (tip pointer, armed tip) "
                   f"{hovered}, leaving it {left}, and another row arms a "
                   f"tip: {plain}")
    return out


def _export_imports_back(window, tab):
    """An export, imported back, reads every pull and adds none."""
    from pathlib import Path

    out = []
    path = str(Path(tab._folder()).parent / "exported.json")
    tab._ask_save = lambda: path
    tab._ask_open = lambda: path
    tab.told.clear()
    total = tab.history.total
    tab._export()
    tab._import()
    said = [text for _title, text in tab.told]
    if not Path(path).exists() or len(said) != 2 \
            or " 0 of them were new" not in said[-1] \
            or tab.history.total != total:
        out.append(f"an export imported back says {said}, the history "
                   f"{total} -> {tab.history.total} pulls: every pull read, "
                   f"none new")
    return out


STEPS = (_nothing_read_until_shown, _gacha_history_draws_its_rows,
         _standings_lists_fit, _rift_divisions_take_their_colours,
         _offensive_stars_carry_their_tip, _export_imports_back)


def _check(work):
    from pathlib import Path

    window = _build(work)
    tab = window.build_tab("gacha")
    folder = Path(work) / "gacha_test"
    import gacha_history as gh
    _write_history(gh.folder_in(folder))
    tab._folder = lambda: gh.folder_in(folder)
    out = []
    for step in STEPS:
        out.extend(f"{step.__name__}: {c}" for c in step(window, tab))
    window.close()
    return {"failures": out, "notes": list(_SAID)}


def run():
    require_qt()
    add_source_to_path()
    out, said = [], []
    for scale in SCALES:
        got = in_qt("checks.check_qt_gacha:_check", scale=scale,
                    args=(tempfile.mkdtemp(prefix="qt_gacha_"),))
        out.extend(f"at {scale:g}x: {c}" for c in got["failures"])
        said.extend(n for n in got["notes"] if n not in said)
    for text in said:
        note(text)
    return out


FAULTS = [
    ("the history read before the tab is shown",
     "ui_qt.gacha_tab:GachaTab.__init__",
     "        self._fill_overall()\n",
     "        self._fill_overall()\n        self.refresh()\n",
     "before it was ever shown"),
    ("pulls drawn without their rarity's colour",
     "ui_qt.gacha_tab:GachaTab._fill_pulls",
     "tone = _tone(tags, STAR_TONES)",
     "tone = None",
     "unknown unit's red"),
    ("a selected row drawn in the highlight's colour",
     "ui_qt.tables:KeepTone.initStyleOption",
     "            option.palette.setColor(QPalette.HighlightedText, tone)\n",
     "            pass\n",
     "loses its warning"),
    ("the filter ignored",
     "ui_qt.gacha_tab:GachaTab._fill_pulls",
     "wanted = FILTERS[max(0, self.filter.currentIndex())][1]",
     "wanted = None",
     "5-star-only filter"),
    ("the first column's ties never cut",
     "views.gacha_sheet:fit_ties",
     "if full > 1 and max(lay.left_ends + [0]) > limit:",
     "if False:",
     "under the second column"),
    ("the second column past the first, not its width short of the room",
     "views.gacha_sheet:layout",
     "start = max(start, room - right)",
     "start = start",
     "second column"),
    ("the pair kept under the banners",
     "ui_qt.gacha_tab:GachaTab._size_standings",
     "wide = pair_width(natural, labels, headers, gap) > width",
     "wide = False",
     "whole width"),
    ("the pair's room not shared",
     "ui_qt.gacha_tab:share_pair",
     "    shown = at(low)\n",
     "    shown = [min(natural[0], room), 1]\n",
     "as many as the other"),
    ("the shared row height kept",
     "ui_qt.gacha_tab:short_rows",
     "    table.verticalHeader().setMinimumSectionSize(1)\n",
     "",
     "cut"),
    ("the Banners list past its rows",
     "ui_qt.gacha_tab:GachaTab._show_banner_rows",
     "max(1, min(count, BANNER_ROWS))",
     "max(1, count)",
     "with every banner family listed"),
    ("a tipped row not underlined",
     "ui_qt.gacha_tab:StandingsTable.data",
     "and self.keys[index.row()] in self.tipped:",
     "and False:",
     "underlined for a tip"),
    ("division rows uncoloured",
     "ui_qt.gacha_tab:Standings.write",
     "        tones = [DIVISION_COLOURS[tag[0].split(\"_\", 1)[1]] if tag "
     "else None\n                 for tag in tags]\n",
     "        tones = [None for tag in tags]\n",
     "Great Rift row"),
]
