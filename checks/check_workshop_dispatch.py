"""The Checklist's `Dispatch for Ingredients` row, the Galactic Disaster
Workshop's daily dispatches, and what the capture keeps for it.

Every way this goes wrong prints a plausible figure:

1. **A sent dispatch holds its slot until it is collected**, so a slot
   naming a site is not a slot sent TODAY: only its day index says so.
2. **No login states the slots.** Only the Workshop's own page does, so
   a capture that forgets them at its start reads no data until the
   page is opened again, and one that misses the send reads the page's
   first answer all day.
3. **The slots open are counted from below** -- the wire shows none
   before it is first opened -- so a second slot the Research Data has
   opened is missing from the row until something says so.

No Tk and no snapshot needed.
"""

import json
import tempfile
from pathlib import Path

from ._harness import add_source_to_path
from .check_capture_history import _addon_class, _Flow
from .check_event_names import _FakeClient

NAME = "Workshop dispatch row"

DAY = 86400
NAMED = "ds99_assignment"
MISSION, ITEM = "ds99_mis_slot", 3999950
# An hour past a daily reset, deep inside the season.
TODAY = 1500
NOW = 1672509600 + TODAY * DAY + 3600
WINDOW = {"start_time": NOW - 10 * DAY, "end_time": NOW + 30 * DAY}
DISPATCHES = {NAMED: {"owner": "disaster_s99", "group": "DISASTER_SEASON",
                      "mission": MISSION, "item": ITEM, "opens": [350, 700]}}


def _slot(number, day, area="ds99_area_01"):
    """A slot as the wire sends it: sent on `day`, or empty for None."""
    return {"res_id": NAMED, "slot_num": number,
            "area_res_id": area if day else "",
            "assignment_day_id": day or 0}


def _raw(*slots, score=None, held=None, window=WINDOW):
    raw = {"event_schedules": {"DISASTER_SEASON": {"disaster_s99": window}}}
    if slots:
        raw["workshop_dispatch_slots"] = {
            NAMED: {str(slot["slot_num"]): slot for slot in slots}}
    if score is not None:
        raw["workshop_progress_mission_entities"] = [
            {"res_id": MISSION, "score": score}]
    if held is not None:
        raw["inventory"] = {"items": [{"res_id": ITEM, "amount": held}]}
    return raw


def _row(ct, raw, now=NOW):
    """The row's reading, without its countdown; None with no row. The
    reader is called by its name, a fault reaching the module's function
    and not the table of readers built from it."""
    if ct.EVENT_KEY_PREFIX + NAMED not in ct._readings(raw, now):
        return None
    window = dict(ct._live_in(ct.DISPATCH_GROUP, raw, now))[NAMED]
    return ct._event_dispatch(raw, NAMED, window, now)


def _readings(ct):
    out = []
    ending = {"start_time": NOW - 80 * DAY, "end_time": NOW + 6 * 3600}
    for raw, want, why in (
            (_raw(_slot(1, TODAY)), ("1/1", ct.CYCLE_DONE),
             "a day with every slot sent is orange: tomorrow brings more"),
            (_raw(_slot(1, TODAY - 1)), ("0/1", ct.TODO),
             "a dispatch sent yesterday waits to be collected"),
            (_raw(_slot(1, None)), ("0/1", ct.TODO),
             "a slot collected and not sent again is open"),
            (_raw(_slot(1, TODAY), _slot(2, TODAY - 1)), ("1/2", ct.TODO),
             "each slot counts"),
            (_raw(_slot(1, TODAY), score=350), ("1/2", ct.TODO),
             "the mission's count opened a slot the wire has not shown"),
            (_raw(_slot(1, TODAY), held=700), ("1/3", ct.TODO),
             "the Research Data held opened two"),
            (_raw(_slot(1, TODAY), score=349, held=349),
             ("1/1", ct.CYCLE_DONE), "one short opens nothing"),
            (_raw(), ("-/1", ct.UNKNOWN),
             "no capture has seen the Workshop's page"),
            (_raw(_slot(1, None), window=ending), ("1/1", ct.DONE),
             "nothing sent on the last day would ever be collected"),
            (_raw(_slot(1, TODAY - 1), window=ending), ("0/1", ct.TODO),
             "yesterday's is still to collect on the last day")):
        got = _row(ct, raw)
        if got != [want]:
            out.append(f"the dispatches read {got!r}, not [{want!r}]: "
                       f"{why} (`_event_dispatch`).")
    over = {"start_time": NOW - 90 * DAY, "end_time": NOW - DAY}
    if _row(ct, _raw(_slot(1, TODAY), window=over)) is not None:
        out.append("the dispatches kept their row past the season's end.")
    return out


def _never_asked(ct):
    """A full day is no unproven ceiling, in either window's copy."""
    from views import checklist_record
    from ui.tabs import checklist_tab
    out = []
    for where, ask in (
            ("Tk", lambda raw, rows: checklist_tab.ChecklistTab
             ._mark_finished(_Tab(), raw, rows)),
            ("Qt", lambda raw, rows: checklist_record.mark_finished(
                None, raw, rows))):
        raw = _raw(_slot(1, TODAY))
        key = ct.EVENT_KEY_PREFIX + NAMED
        rows = {key: list(ct._readings(raw, NOW)[key])}
        if ask(raw, rows):
            out.append(f"the {where} tab asked `Finished?` of a day's "
                       f"dispatches: answered, the row sits green with the "
                       f"finished while tomorrow's go unsent.")
    return out


class _Tab:
    class context:
        checklist_manager = None


def _reply(addon, qid, **fields):
    addon.websocket_message(_Flow([{"res": "ok", "qid": qid, **fields}]))


def _capture(ct):
    out = []
    Addon = _addon_class()
    folder = Path(tempfile.mkdtemp(prefix="capture_dispatch_"))
    seed = {NAMED: {"1": _slot(1, TODAY - 1)}}
    (folder / "memory_fragments_20260101_000000.json").write_text(
        json.dumps({"workshop_dispatch_slots": seed}), encoding="utf-8")
    addon = Addon(folder, log_callback=lambda *a, **k: None)
    addon.inventory_data = {"items": []}

    def read():
        addon._save_data()
        saved = json.loads(Path(addon.saved_path).read_text(
            encoding="utf-8"))
        saved["event_schedules"] = _raw()["event_schedules"]
        return _row(ct, saved)

    def expect(want, why):
        got = read()
        if got != [want]:
            out.append(f"{why}, the dispatches read {got!r}, not "
                       f"[{want!r}]: see `_read_workshop` in "
                       f"capture/addon.py.")

    expect(("0/1", ct.TODO), "beside a snapshot holding a slot sent "
                             "yesterday, before the page is opened")
    # The replies of websocket_debug_20261223_181409, in their order: a
    # collection empties every slot, a send names its own.
    _reply(addon, 1, slot_list=[_slot(1, None), _slot(2, None)])
    expect(("0/2", ct.TODO), "after a collection")
    _reply(addon, 2, slot=_slot(1, TODAY))
    expect(("1/2", ct.TODO), "after one slot is sent")
    _reply(addon, 3, slot=_slot(2, TODAY))
    # Another reply's own `slot`, which is no dispatch.
    _reply(addon, 4, slot={"res_id": NAMED, "slot_num": 3})
    expect(("2/2", ct.CYCLE_DONE), "after both are sent")
    _reply(addon, 5, workshop_progress_mission_entities=[
        {"res_id": MISSION, "score": 700}])
    expect(("2/3", ct.TODO), "after a login whose mission opens a third")
    return out


def _client(gc):
    """The client's reading: the season's Workshop, its dispatch, and
    what opens each slot. A season without one has no entry."""
    got = gc.dispatches(_FakeClient({
        gc.DISASTER_SEASONS: [
            {"id": "disaster_s97"},
            {"id": "disaster_s99", gc.SEASON_POWER: "ds99_power"},
            {"id": "disaster_s98", gc.SEASON_POWER: "ds98_power"}],
        gc.POWER_CONTENTS: [
            {"id": "ds98_power", "power_content_type": "OTHER",
             "power_content_multiple_link": "ds99_workshop"},
            {"id": "ds99_power", "power_content_type": gc.WORKSHOP_POWER,
             "power_content_multiple_link": "ds99_workshop"}],
        gc.WORKSHOP_TABLE: [{"id": "ds99_workshop",
                             "link_workshop_assignment_define_id": NAMED}],
        gc.DISPATCH_TABLE: [{
            "id": NAMED, "slot_1_link_unlock_condition_state_id": "none",
            "slot_3_link_unlock_condition_state_id": "gate_2",
            "slot_2_link_unlock_condition_state_id": "gate_1"}],
        gc.UNLOCK_CONDITIONS: [
            {"id": "gate_1", "condition_multiple_link": MISSION,
             "condition_value": "350"},
            {"id": "gate_2", "condition_multiple_link": MISSION,
             "condition_value": "700"}],
        gc.WORKSHOP_MISSIONS: [{"id": MISSION,
                                "opt_1_multiple_link": f"[{ITEM}]"}],
    }, {}))
    if got != DISPATCHES:
        return [f"the client's dispatches read {got!r}, not {DISPATCHES!r} "
                f"(`game_client.dispatches`)."]
    return []


def run():
    add_source_to_path()
    import game_client as gc
    from views import checklist as ct

    failures = _client(gc)
    try:
        gc.use({"dispatches": DISPATCHES})
        for probe in (_readings, _never_asked, _capture):
            failures.extend(probe(ct))
    finally:
        gc.use(None)
    return failures


# What this check must catch, for `checks/faults.py`.
FAULTS = [
    ("yesterday's dispatch counted as today's",
     "views.checklist:_event_dispatch",
     "else sum(1 for day in out if day == today))", "else len(out))",
     "waits to be collected"),
    ("a full day read green", "views.checklist:_event_dispatch",
     "DONE if last else CYCLE_DONE", "DONE", "is orange"),
    ("the last day read as any other", "views.checklist:_event_dispatch",
     "last = _last_cycle(window, now)", "last = False",
     "would ever be collected"),
    ("the mission's count unread", "views.checklist:_event_dispatch",
     'if isinstance(row, dict) and row.get("res_id") == mission]',
     "if False]", "the mission's count opened"),
    ("the Research Data held unread", "views.checklist:_event_dispatch",
     "[item_amounts.held(raw).get(item)]", "[]", "held opened two"),
    ("no capture of the slots read as none sent",
     "views.checklist:_event_dispatch", "    if not rows:\n",
     "    if False:\n", "has seen the Workshop's page"),
    ("the season's end ignored", "views.checklist:_live_in",
     "for season, window in schedules.all_live(owners, raw, now)",
     "for season, window in raw['event_schedules'][owners].items()",
     "past the season's end"),
    ("a day asked Finished? in Tk",
     "ui.tabs.checklist_tab:ChecklistTab._mark_finished",
     "not_asked |= set(game_client.known_dispatches())", "pass",
     "the Tk tab asked"),
    ("a day asked Finished? in Qt",
     "views.checklist_record:mark_finished",
     "not_asked |= set(game_client.known_dispatches())", "pass",
     "the Qt tab asked"),
    ("a slot after the first unordered", "game_client:dispatches",
     "for _n, column in sorted(", "for _n, column in list(",
     "the client's dispatches read"),
    ("another power content taken for a Workshop",
     "game_client:dispatches",
     'if row.get("power_content_type") == WORKSHOP_POWER}', "}",
     "the client's dispatches read"),
    ("the slots not seeded from the last snapshot", "capture.addon:Addon",
     "        held = previous.get(DISPATCH_FIELD)", "        held = None",
     "before the page is opened"),
    ("a send's own reply unread", "capture.addon:Addon",
     '                    + [data.get("slot")]):', "                    + []):",
     "after one slot is sent"),
    ("a page's slots unread", "capture.addon:Addon",
     '        rows = data.get("slot_list")', "        rows = None",
     "after a collection"),
    ("any reply's `slot` taken for a dispatch", "capture.addon:Addon",
     '"assignment_day_id" in row', "True", "after both are sent"),
    ("the Workshop's missions dropped", "capture.addon:Addon",
     '                    "workshop_progress_mission_entities"):',
     "                    ):", "whose mission opens a third"),
]
