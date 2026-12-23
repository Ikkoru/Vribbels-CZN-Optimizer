"""The Checklist's Joint Operation: Core Break rows, and what the capture
keeps for it.

Every way this goes wrong prints a plausible figure:

1. **The week's Operation Points are every tier row's `score`**, all
   alike, and a tier is a `MULTI_WEEKLY_POINT` row. The operation's
   other achievements sit in the same table with scores of their own
   (a card count, a damage total), and one read as the week's points
   says done, or a number that is no week's.
2. **A row's `issued_time` is when it was first issued**, never moved
   by progress, so a row from before the weekly reset is last week's:
   read, it says the week is done before it is played.
3. **The capture folds three sources into one table**: the login's
   `multiplay_achievement_entities` whole, progress under
   `mission_condition.condition.multiplay_achievement`, and a claim's
   `achievement_entities` with their `multiplay_id`. Missed, the row
   reads the login's copy until the next launch, as the Chaos progress
   row once did (`websocket_debug_20261204_101344`: the login's table
   empty, one clear then 5000 on every tier).

No Tk and no snapshot needed.
"""

import json
import tempfile
from pathlib import Path

from ._harness import add_source_to_path, no_shipped_limits
from .check_capture_history import _Flow, _addon_class

NAME = "Core Break weekly row"

OPERATION = "multiplay_core_break_s001"
# A Thursday past the 2026-11-30 reset, inside the operation's window.
NOW = 1796380800
WINDOW = {"start_time": NOW - 3 * 86400, "end_time": NOW + 60 * 86400}


def _tier(n, score, issued):
    return {"res_id": f"core_break_s001_{n}", "score": score,
            "issued_time": issued, "complete_time": 0}


def _flat(rows):
    """The table as the login sends it: {res_id: row}, each row naming
    its operation."""
    return {row["res_id"]: dict(row, multiplay_id=OPERATION) for row in rows}


def _snapshot(rows=None, window=True):
    raw = {"event_schedules": {"MULTIPLAY_SEASON": {
        OPERATION: WINDOW if window else {
            "start_time": NOW - 90 * 86400,
            "end_time": NOW - 30 * 86400}}}}
    if rows is not None:
        raw["multiplay_achievement_entities"] = {
            OPERATION: {row["res_id"]: row for row in rows}}
    return raw


def run():
    add_source_to_path()
    with no_shipped_limits():
        failures = _readings()
    return failures + _event_row() + _capture()


def _readings():
    import game_client
    import shop_stock
    from views.checklist import (
        DISASTER_NOT_OPEN,
        DONE,
        MUTED,
        NO_DATA,
        TODO,
        UNKNOWN,
        _readings,
    )
    started = int(shop_stock.period_start("weekly", {}, NOW))
    this_week, last_week = started + 600, started - 600
    failures = []

    def read(raw):
        return _readings(raw, NOW).get("core_break")

    cases = (
        (_snapshot(), [(f"{NO_DATA}/5000", UNKNOWN)],
         "the operation running and no capture holding its table"),
        (_snapshot([_tier(n, 3000, this_week) for n in range(1, 6)]),
         [("3000/5000", TODO)], "3000 points this week"),
        (_snapshot([_tier(n, 6500, this_week) for n in range(1, 6)]),
         [("5000/5000", DONE)], "6500 points this week, capped"),
        (_snapshot([_tier(n, 5000, last_week) for n in range(1, 6)]),
         [("0/5000", TODO)], "last week's 5000, issued before the reset"),
        (_snapshot([_tier(1, 2000, this_week),
                    _tier(9, 120000, this_week)]),
         [("2000/5000", TODO)],
         "2000 points and another achievement of the operation at 120000"),
        (dict(_snapshot(), multiplay_achievement_entities=_flat(
            [_tier(n, 5000, this_week) for n in range(1, 6)])),
         [("5000/5000", DONE)],
         "5000 points this week in a table saved flat, as the login's"),
        (_snapshot([_tier(1, 5000, this_week)], window=False),
         [(DISASTER_NOT_OPEN, MUTED)], "no operation running"),
    )
    for raw, want, what in cases:
        got = read(raw)
        if got != want:
            failures.append(
                f"with {what}, Joint Operation: Core Break reads {got!r}, "
                f"not {want!r}. The week's points are the tier rows' "
                f"`score` issued since the weekly reset, capped at the top "
                f"tier: see `MULTIPLAY_FIELD` in checklist_tab.")

    # The client's tiers stand over the module's.
    game_client._limits = {"multiplay_weekly": {
        f"core_break_s001_{n}": 1500 * n for n in range(1, 5)}}
    try:
        got = read(_snapshot([_tier(n, 5000, this_week)
                              for n in range(1, 5)]))
    finally:
        game_client._limits = None
    want = [("5000/6000", TODO)]
    if got != want:
        failures.append(
            f"with the client's tiers topping out at 6000, 5000 points "
            f"read {got!r}, not {want!r}: the client's "
            f"`MULTI_WEEKLY_POINT` rows (`multiplay_weekly`) are the "
            f"week's tiers where it states them.")
    return failures


def _event_row():
    """The operation's event reads its achievements claimed once against
    the client's, the week's tiers left out."""
    import game_client
    from views.checklist import DONE, TODO, _event_missions
    failures = []

    def claimed(*numbers, unclaimed=()):
        return [dict(_tier(n, 5, NOW), complete_time=NOW) for n in numbers] \
            + [_tier(n, 5, NOW) for n in unclaimed]

    game_client.use({"operation_events": {"event_core_break_1": {
        OPERATION: [f"core_break_s001_{n}" for n in (6, 7, 8)],
        "multiplay_core_break_s002": ["core_break_s002_1"]}}})
    try:
        for raw, want, what in (
                (_snapshot(claimed(1, 6, unclaimed=(7,))), [("1/3", TODO)],
                 "one claimed, one met and one not begun"),
                (_snapshot(claimed(6, 7, 8)), [("3/3", DONE)],
                 "all three claimed"),
                (dict(_snapshot(), multiplay_achievement_entities=_flat(
                    claimed(6, 7))), [("2/3", TODO)],
                 "two claimed in a table saved flat"),
                (_snapshot(), [], "no capture holding the table"),
                (_snapshot(claimed(6), window=False), [],
                 "no operation running")):
            got = _event_missions(raw, "event_core_break_1", WINDOW, NOW)
            if got != want:
                failures.append(
                    f"with {what}, Core Break's event reads {got!r}, not "
                    f"{want!r}: its row counts the running operation's "
                    f"achievements claimed (`_operation_progress`).")
    finally:
        game_client.use(None)
    return failures


def _reply(addon, qid, **fields):
    addon.websocket_message(_Flow([{"res": "ok", "qid": qid, **fields}]))


def _capture():
    from views.checklist import DONE, TODO, _readings
    import shop_stock
    started = int(shop_stock.period_start("weekly", {}, NOW))
    Addon = _addon_class()
    failures = []
    folder = Path(tempfile.mkdtemp(prefix="capture_multiplay_"))
    held = {OPERATION: {"core_break_s001_1": _tier(1, 1000, started + 60)}}
    (folder / "memory_fragments_20261201_000000.json").write_text(
        json.dumps({"multiplay_achievement_entities": held}),
        encoding="utf-8")
    addon = Addon(folder, log_callback=lambda *a, **k: None)
    if addon.multiplay_achievements != held:
        failures.append(
            f"a capture started beside a snapshot holding the Joint "
            f"Operation's table holds {addon.multiplay_achievements!r} "
            f"before the login restates it: every save in between writes "
            f"none, and the Core Break row reads no data.")
    flat = folder / "flat"
    flat.mkdir()
    (flat / "memory_fragments_20261201_000000.json").write_text(
        json.dumps({"multiplay_achievement_entities": _flat(
            [_tier(1, 1000, started + 60)])}), encoding="utf-8")
    seeded = Addon(flat, log_callback=lambda *a, **k: None)
    if list(seeded.multiplay_achievements or {}) != [OPERATION]:
        failures.append(
            f"a capture started beside a snapshot holding the table flat "
            f"holds operations {list(seeded.multiplay_achievements or {})}"
            f", not [{OPERATION!r}]: a snapshot written flat is regrouped "
            f"by `multiplay_id` when read back (`_by_operation`).")
    addon.inventory_data = {"memory_fragments": []}

    def saved_row():
        addon._save_data()
        saved = json.loads(Path(addon.saved_path).read_text(
            encoding="utf-8"))
        saved["event_schedules"] = {"MULTIPLAY_SEASON": {OPERATION: WINDOW}}
        return saved, _readings(saved, NOW).get("core_break")

    issued = started + 3600
    _reply(addon, 1, multiplay_achievement_entities={})
    _reply(addon, 2, mission_condition={"condition": {
        "multiplay_achievement": [
            dict(_tier(n, 5000, issued), group_id=OPERATION,
                 condition_type="MULTI_WEEKLY_POINT") for n in range(1, 6)]
        + [dict(_tier(7, 1, issued), group_id=OPERATION,
                condition_type="MULTI_USE_CARD_IN_TURN__NUM")],
        "disaster_achievement": [{
            "res_id": "disaster_s05_126", "group_id": "disaster_s05",
            "score": 7, "issued_time": issued, "complete_time": 0}]}})
    saved, got = saved_row()
    if got != [("5000/5000", DONE)]:
        failures.append(
            f"after the login's empty table and a clear reporting 5000 "
            f"points, the row reads {got!r}, not [('5000/5000', "
            f"{DONE!r})]. The clear's `mission_condition.condition."
            f"multiplay_achievement` is the only word of it until the "
            f"next login: see `_note_multiplay` in capture/addon.py.")
    if "disaster_s05" in (saved.get("multiplay_achievement_entities")
                          or {}):
        failures.append(
            "a Galactic Disaster progress report was folded into the "
            "Joint Operations' table.")

    _reply(addon, 3, achievement_entities=[
        dict(_tier(1, 5000, issued), complete_time=issued + 60,
             multiplay_id=OPERATION, version=1)])
    _reply(addon, 4, mission_condition={"condition": {
        "multiplay_achievement": [dict(_tier(1, 5000, issued),
                                       group_id=OPERATION)]}})
    row = (addon.multiplay_achievements or {}).get(OPERATION, {}).get(
        "core_break_s001_1") or {}
    if row.get("complete_time") != issued + 60:
        failures.append(
            f"a claimed tier followed by a progress report holds "
            f"complete_time {row.get('complete_time')!r}, not the "
            f"claim's {issued + 60}: a claim's `achievement_entities` "
            f"went unread, or a report's complete_time of 0 unclaimed it.")

    reissued = issued + 7 * 86400
    _reply(addon, 5, mission_condition={"condition": {
        "multiplay_achievement": [dict(_tier(1, 1000, reissued),
                                       group_id=OPERATION)]}})
    row = addon.multiplay_achievements[OPERATION]["core_break_s001_1"]
    if row.get("complete_time"):
        failures.append(
            f"a tier issued anew the next week holds last week's claim "
            f"({row!r}): a row issued anew starts unclaimed.")

    _reply(addon, 6, multiplay_achievement_entities=_flat(
        [_tier(n, 5000, issued) for n in range(1, 6)]))
    saved, got = saved_row()
    if got != [("5000/5000", DONE)] or list(
            saved.get("multiplay_achievement_entities") or {}) != [OPERATION]:
        failures.append(
            f"after a login sending 5000 points flat, {{res_id: row}} "
            f"(websocket_debug_20261206_125606), the row reads {got!r} and "
            f"the saved table's keys are "
            f"{list(saved.get('multiplay_achievement_entities') or {})[:3]}"
            f": the login's rows are grouped by their `multiplay_id` "
            f"(`_by_operation`).")

    _reply(addon, 7, multiplay_achievement_entities={})
    _saved, got = saved_row()
    if got != [("0/5000", TODO)]:
        failures.append(
            f"after a login restating the table empty, the row reads "
            f"{got!r}, not [('0/5000', {TODO!r})]: the login's table "
            f"replaces the capture's whole.")
    return failures


FAULTS = [
    ("the event's achievements unread", "views.checklist:_event_missions",
     "            or _operation_progress(raw, name, now)\n", "",
     "Core Break's event reads"),
    ("an achievement met counted as claimed",
     "views.checklist:_operation_progress",
     'rows[reward].get("complete_time")', 'rows[reward].get("score")',
     "one met and one not begun"),
    ("a flat table unread", "views.checklist:_operation_rows",
     'and row.get("multiplay_id") == operation', "and False", "saved flat"),
    ("last week's rows read", "views.checklist:_operation_points",
     "if _is_count(issued) and issued < started:", "if False:",
     "last week's 5000"),
    ("every row of the operation read",
     "views.checklist:_operation_points",
     "if res_id not in tiers or not isinstance(row, dict) \\",
     "if not isinstance(row, dict) \\", "another achievement"),
    ("the points not capped", "views.checklist:_readings",
     "min(points, full)", "points", "capped"),
    ("the client's tiers ignored", "views.checklist:_operation_tiers",
     "tiers = held if isinstance(held, dict) and held else CORE_BREAK_TIERS",
     "tiers = CORE_BREAK_TIERS", "the client's tiers"),
    ("progress not folded", "capture.addon:Addon",
     '                    moving.get("multiplay_achievement") or ()',
     "                    ()", "only word of it"),
    ("a claim not folded", "capture.addon:Addon",
     '                [(row, "multiplay_id") for row in (',
     '                [(row, "season_id") for row in (',
     "claim's `achievement_entities`"),
    ("a report unclaims", "capture.addon:_fold_achievement",
     '    if row.get("complete_time"):\n'
     '        held["complete_time"] = row["complete_time"]',
     '    held["complete_time"] = row.get("complete_time", 0)',
     "claim's `achievement_entities`"),
    ("a reissued row kept claimed", "capture.addon:_fold_achievement",
     '        held.pop("complete_time", None)', "        pass",
     "issued anew"),
    ("the table not saved", "capture.addon:Addon",
     "            MULTIPLAY_FIELD: self.multiplay_achievements,",
     '            "multiplay_unsaved": self.multiplay_achievements,',
     "only word of it"),
    ("not seeded from the last snapshot", "capture.addon:Addon",
     "        held = previous.get(MULTIPLAY_FIELD)",
     "        held = None", "before the login restates"),
    ("a login's table not replacing", "capture.addon:Addon",
     "            self.multiplay_achievements = _by_operation(table)",
     "            self.multiplay_achievements = (\n"
     "                self.multiplay_achievements or {}) | _by_operation(\n"
     "                table)",
     "replaces the capture's whole"),
    ("the login's rows taken as operations", "capture.addon:_by_operation",
     '        if "res_id" not in value:',
     "        if True:", "grouped by their `multiplay_id`"),
    ("a flat snapshot seeded as is", "capture.addon:Addon",
     "            self.multiplay_achievements = _by_operation(held)",
     "            self.multiplay_achievements = held",
     "regrouped by `multiplay_id`"),
]
