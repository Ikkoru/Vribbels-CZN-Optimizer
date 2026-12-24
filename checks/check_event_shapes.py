"""The event shapes a Checklist row has to recognise before it can count.

Every one of these misreads as a plausible number rather than an error:

* a **Node List** is scheduled by its own number and its missions carry
  a combatant's, so a reader pairing by name finds no rows and the row
  shows a deadline and nothing else;
* an **earlier instalment's rows** outlive its schedule, and the stem
  that finds a devil event's later days swallowed all of them -- one
  arena read as holding 40 rewards where it held 17;
* the game client can name one instalment **twice**, under its
  schedule's id and its own, and a family rule counting ids lets it
  agree with itself;
* a **final reward** is invisible until claimed, so the row has to know
  the event pays one to say it is waiting;
* a **step track** is one accumulating mission row that is never itself
  claimed, and read as a mission it is `0/1+?` for the event's whole run;
* a **trial split** into its ★4s and its ★5 is two rewards and one, and
  padded to three a banner a finished trial stays red;
* a **countdown check-in** and a **payment event** keep their claims in
  tables no mission reader looks at, and read nothing without their own;
* an event's **first mission row** comes only once something counts, and
  until then an event the client holds must read 0 of its total;
* an event of **one mission done N times** is one reward, and counted
  as rewards says 0/1 for the event's whole run;
* a row with **nothing read** but its deadline has no way to be done
  unless it is asked.

`docs/events.md` has the evidence for each. No Tk, no snapshot and no
game client needed: the client's totals are given in the shape
`game_client.known_event_totals` returns, and its other facts through
`game_client.use`.
"""

from types import SimpleNamespace

from ._harness import add_source_to_path

NAME = "event shapes"

NOW = 1789380000
DAY = 24 * 3600


def _mission(res_id, issued=None, claimed=False):
    row = {"res_id": res_id, "complete_time": 1 if claimed else 0}
    if issued is not None:
        row["issued_time"] = issued
    return row


def _raw(missions=(), records=(), schedules=None):
    raw = {"mission_entities": {row["res_id"]: row for row in missions}}
    if records:
        raw["event_mission_reward_entities"] = list(records)
    if schedules:
        raw["event_schedules"] = schedules
    return raw


def _onto(ct, raw, known=None, goals=None):
    """`raw` with the client's totals put on it, as a refresh does.
    `known` is {event id: (rewards, final, steps)} and `goals` {event
    id: count}; none where not given, never the machine's own client."""
    ct.event_totals_onto(raw, NOW, known or {}, {}, goals or {})
    return raw


def _asked(ct, raw, name, segments):
    """What `_mark_finished` asks of one row: (claimed, total, ticked),
    or None where it asks nothing."""
    key = ct.EVENT_KEY_PREFIX + name
    stub = SimpleNamespace(context=SimpleNamespace())
    from ui.tabs.checklist_tab import ChecklistTab
    return ChecklistTab._mark_finished(
        stub, raw, {key: tuple(segments)}).get(key)


def _node_lists(ct):
    """A Node List owns the instalment its window saw issued FIRST."""
    out = []
    six = {"start_time": NOW - 40 * DAY, "end_time": NOW - 19 * DAY}
    seven = {"start_time": NOW - 19 * DAY + 3600, "end_time": NOW + 2 * DAY}
    missions = (
        # An instalment older than both windows: nobody's.
        _mission("event_node_1055_1_01", issued=NOW - 90 * DAY),
        _mission("event_node_30113_1_01", issued=NOW - 39 * DAY),
        # Issued days in, inside SEVEN's window: still six's instalment,
        # because its FIRST row places it.
        _mission("event_node_30113_2_01", issued=NOW - 10 * DAY),
        _mission("event_node_30115_1_01", issued=NOW - 18 * DAY),
        _mission("event_node_30115_achievement_01", issued=NOW - 9 * DAY),
    )
    raw = _raw(missions, schedules={"EVENT_NODELIST_PAGE": {
        "event_nodelist_006": six, "event_nodelist_007": seven}})
    for name, want in (
            ("event_nodelist_006", ["event_node_30113_1_01",
                                    "event_node_30113_2_01"]),
            ("event_nodelist_007", ["event_node_30115_1_01",
                                    "event_node_30115_achievement_01"])):
        got = ct._event_rows(raw, name)
        if got != want:
            out.append(
                f"{name} took {got!r}, not {want!r}. A Node List's missions "
                f"carry the combatant's number and the schedule carries its "
                f"own, so the only link is WHEN the instalment's first row "
                f"was issued -- inside the schedule's window, and nobody "
                f"else's.")

    # No window, no pairing: without one every instalment would do.
    bare = _raw(missions, schedules={"EVENT_NODELIST_PAGE": {
        "event_nodelist_007": {}}})
    if ct._event_rows(bare, "event_nodelist_007"):
        out.append(
            "a Node List with no window took rows. Time is the only link "
            "to its missions, and without a window it would link to all "
            "of them.")

    # Four of the seven lists on record keep their completion record on
    # the ACHIEVEMENT page, under the instalment's own id.
    flagged = dict(raw, event_mission_reward_entities=[{
        "res_id": "event_node_30115_achievement", "reward_step": 0,
        "version": 0, ct.EVENT_DONE_FLAG: ct.EVENT_DONE_VALUE}])
    if not ct._event_finished(flagged, "event_nodelist_007"):
        out.append(
            "event_node_30115_achievement did not finish event_nodelist_007. "
            "Node Lists can keep their completion record on the "
            "achievement page, under the instalment the list owns.")
    if ct._event_finished(flagged, "event_nodelist_006"):
        out.append("one Node List's completion record finished another.")
    return out


def _earlier_instalments(ct):
    """Rows issued before every row of the event's own are not its."""
    out = []
    july = NOW - 60 * DAY
    missions = [_mission("event_arena_1_1_%02d" % n, issued=july - 110 * DAY)
                for n in range(1, 4)]
    missions += [_mission("event_arena_2_1_01", issued=july + DAY),
                 _mission("event_arena_2_2_01", issued=july + 2 * DAY)]
    raw = _raw(missions, schedules={"EVENT_ARENA": {"event_arena_2": {
        "start_time": july, "end_time": july + 21 * DAY}}})
    got = ct._event_rows(raw, "event_arena_2")
    if got != ["event_arena_2_1_01", "event_arena_2_2_01"]:
        out.append(
            f"event_arena_2 took {got!r}. arena_1's rows outlived its "
            f"schedule, and the stem that finds a devil event's later DAYS "
            f"took them as arena_2's -- counting one instalment as 40 "
            f"rewards where it held 17. A row issued before any of the "
            f"event's own belongs to an earlier instalment.")

    # The devil's later days arrive WITH day one, in its opening batch,
    # and must still be taken.
    batch = NOW - 5 * DAY
    devil = [_mission("event_devil_%02d_%02d" % (day, task), issued=batch)
             for day in range(1, 8) for task in range(1, 4)]
    raw = _raw(devil, schedules={"EVENT_SCHEDULE": {
        "event_schedule_devil_001": {"start_time": batch - DAY,
                                     "end_time": batch + 20 * DAY}}})
    got = len(ct._event_rows(raw, "event_schedule_devil_001"))
    if got != 21:
        out.append(
            f"the devil event took {got} of its 21 rows. Its later days "
            f"were issued in the same batch as day one, which is not "
            f"earlier than day one.")
    return out


def _season_namesakes(ct):
    """An event whose id says `season` takes no row or record of one
    whose id does not, and still takes its own."""
    out = []
    name = "event_chaos_assault_season_1"
    schedules = {"EVENT_SCHEDULE": {name: {
        "start_time": NOW - DAY, "end_time": NOW + 80 * DAY}}}
    older = _mission("event_chaos_assault_1_1", issued=NOW - 200 * DAY)
    record = {"res_id": "event_chaos_assault_1", "event_achieve_state": 0,
              "reward_step": 3, "version": 2}
    raw = _raw([older], records=[record], schedules=schedules)
    if ct._event_rows(raw, name) or ct._event_records(raw, name):
        out.append(
            f"{name} took the rows {ct._event_rows(raw, name)!r} and the "
            f"records {ct._event_records(raw, name)!r} of "
            f"event_chaos_assault_1: the two ids differ by the word "
            f"`season` alone, and the older event's three claimed steps "
            f"read as the newer one's 3/3.")
    raw = _raw([older, _mission(name, issued=NOW)], schedules=schedules)
    if ct._event_rows(raw, name) != [name]:
        out.append(f"{name} took {ct._event_rows(raw, name)!r}, not its own "
                   f"mission, whose id is the event's.")
    raw = _raw(schedules={"EVENT_SCHEDULE": {"event_schedule_love_4": {
        "start_time": NOW - DAY, "end_time": NOW + DAY}}},
        records=[dict(record, res_id="event_season_love_4")])
    if not ct._event_records(raw, "event_schedule_love_4"):
        out.append("event_schedule_love_4 lost its record "
                   "event_season_love_4: `season` is spare where only the "
                   "record's id has it.")
    return out


def _client_totals(ct):
    """The client's total is the event's, under either of its ids."""
    out = []
    live = {"start_time": NOW - 5 * DAY, "end_time": NOW + 10 * DAY}
    name = "event_schedule_probe_2"

    def event(known, claimed, held=3):
        missions = [_mission("event_probe_2_%02d" % n, claimed=n <= claimed)
                    for n in range(1, held + 1)]
        raw = _onto(ct, _raw(missions, schedules={
            "EVENT_SCHEDULE": {name: live}}), known)
        return ct._event_missions(raw, name, live, NOW), raw

    # Held under the instalment's own id while the schedule names it
    # the long way: `_event_key` makes the two one.
    got, raw = event({"event_probe_2": (6, 0, 0)}, claimed=1)
    if got != [("1/6", ct.TODO)]:
        out.append(
            f"three rows issued of an event the client holds as six read "
            f"{got!r}, not 1/6. The client states the whole event, so "
            f"there is no floor to mark and nothing still to guess.")
    if name not in raw.get(ct.EVENT_CLIENT_FIELD, {}):
        out.append(
            f"the client's `event_probe_2` did not reach {name}. The game "
            f"names some instalments both ways, and the client's tables "
            f"may hold either.")

    # Every reward the client lists claimed is the whole event: green
    # with no word from the game, which no floor could ever be.
    got, _raw_rows = event({name: (3, 0, 0)}, claimed=3)
    if got != [("3/3", ct.DONE)]:
        out.append(
            f"every reward the client lists claimed reads {got!r}, not "
            f"3/3 done.")

    # Its own entry beats its family's.
    got, raw = event({"event_probe_1": (20, 0, 0), "event_probe_3": (20, 0, 0),
                      name: (6, 0, 0)}, claimed=1)
    if got != [("1/6", ct.TODO)] or raw.get(ct.EVENT_TOTALS_FIELD):
        out.append(
            f"an event the client holds as six, in a family of twenties, "
            f"reads {got!r} with family totals "
            f"{raw.get(ct.EVENT_TOTALS_FIELD)!r}. The family speaks only "
            f"for an event the client does not hold.")

    # More rows than the client lists: paired wrongly, or the event
    # grew after the client was read. The wire's own reading answers.
    got, _raw_rows = event({name: (2, 0, 0)}, claimed=3)
    if got != [("3/3" + ct.UNKNOWN_MORE, ct.FLOOR)]:
        out.append(
            f"three rows against a client total of two read {got!r}, not "
            f"the floor. A total the rows in hand have outgrown is wrong "
            f"about this event, and a reading built on it would say less "
            f"is left than the account can see.")
    return out


def _one_instalment_votes_once(ct):
    """Two ids of one instalment are one vote for the family."""
    out = []
    known = {"event_schedule_arena_2": (17, 0, 0), "event_arena_2": (17, 0, 0)}
    got = ct.family_total("event_arena_3", known)
    if got is not None:
        out.append(
            f"one arena under two ids answered for the family with {got!r}. "
            f"`event_schedule_arena_2` and `event_arena_2` are the same "
            f"instalment, and one instalment is a number rather than a "
            f"pattern.")
    known["event_schedule_arena_1"] = (17, 0, 0)
    if ct.family_total("event_arena_3", known) != 17:
        out.append("two real instalments of one family did not agree on 17.")
    # The live instalment's twin must not vote for it either.
    if ct.family_total("event_arena_2", known) is not None:
        out.append(
            "a live instalment's own twin id voted on its total. The "
            "client's word on an event it holds is read directly, not as "
            "family history.")

    # A final reward wants one instalment paying one, not two.
    if not ct.family_final("event_arena_3", {"event_arena_1": (17, 1, 0)}):
        out.append(
            "one instalment paying a final reward did not mark its "
            "family. Being wrong costs a row asking Finished? over a "
            "reward that is not there; missing it costs the reward.")
    if ct.family_final("event_arena_3", {"event_arena_3": (17, 1, 0)}):
        out.append("an event counted as its own family's history.")
    return out


def _final_rewards(ct):
    """A final reward the client lists, or one its family paid."""
    out = []
    live = {"start_time": NOW - 5 * DAY, "end_time": NOW + 10 * DAY}
    name = "event_probe_2"

    def event(known, claimed, final_taken=False):
        missions = [_mission("event_probe_2_%02d" % n, claimed=n <= claimed)
                    for n in range(1, 4)]
        records = []
        if final_taken:
            records.append({"res_id": name, "reward_step": 0, "version": 0,
                            ct.EVENT_DONE_FLAG: ct.EVENT_DONE_VALUE})
        raw = _onto(ct, _raw(missions, records, {
            "EVENT_SCHEDULE": {name: live}}), known)
        return ct._event_missions(raw, name, live, NOW), raw

    held = {name: (3, 1, 0)}
    got, raw = event(held, claimed=3)
    if got != [("3/4", ct.FINAL_WAITING)]:
        out.append(
            f"every row claimed of an event the client says pays a final "
            f"reward reads {got!r}, not 3/4 waiting. The final reward is "
            f"invisible until claimed; the client is what says it is "
            f"there.")
    asked = _asked(ct, raw, name, got)
    if asked is not None:
        out.append(
            f"a final reward the client lists asked Finished? "
            f"({asked!r}). The client says it exists, so there is nothing "
            f"for the answer to settle.")
    got, _raw_rows = event(held, claimed=2)
    if got != [("2/4", ct.TODO)]:
        out.append(f"a row still unclaimed beside a listed final reward "
                   f"reads {got!r}, not 2/4.")
    got, _raw_rows = event(held, claimed=3, final_taken=True)
    if got != [("4/4", ct.DONE)]:
        out.append(
            f"a final reward the game has recorded as taken reads {got!r}, "
            f"not 4/4 done.")

    # **An event the client does not hold** borrows its family's: a
    # final reward known that way is a guess, and the row asks.
    family = {"event_probe_1": (3, 1, 0)}
    got, raw = event(family, claimed=3)
    want = [("3/4" + ct.UNKNOWN_MORE, ct.FINAL_WAITING)]
    if got != want:
        out.append(
            f"every row claimed, in a family whose last instalment paid a "
            f"final reward, reads {got!r}, not {want!r}. Nothing else says "
            f"this one has one waiting.")
    asked = _asked(ct, raw, name, got)
    if asked != (3, 4, False):
        out.append(
            f"a final reward known only from the family did not ask "
            f"Finished? ({asked!r}). The person who can see the game is the "
            f"one who knows whether this instalment has one.")
    got, _raw_rows = event(family, claimed=2)
    if got != [("2/4" + ct.UNKNOWN_MORE, ct.FLOOR)]:
        out.append(
            f"a row still unclaimed beside a family's final reward reads "
            f"{got!r}. The final is counted in the total, and the row is "
            f"an ordinary floor until the rows are all taken.")

    # A family that never paid one reads as it always did.
    got, raw = event({"event_probe_1": (3, 0, 0)}, claimed=3)
    if got != [("3/3" + ct.UNKNOWN_MORE, ct.FLOOR)] \
            or name in raw.get(ct.EVENT_FINALS_FIELD, ()):
        out.append(
            f"an event whose family paid no final reward reads {got!r}. "
            f"Nothing says it has one.")
    return out


def _step_tracks(ct):
    """A step track is read off its record, never its one mission row."""
    out = []
    live = {"start_time": NOW - 5 * DAY, "end_time": NOW + 10 * DAY}
    name = "event_schedule_love_9"

    def event(known, step=None, flag=0):
        records = []
        if step is not None:
            records.append({"res_id": "event_season_love_9",
                            "reward_step": step, "version": 3,
                            ct.EVENT_DONE_FLAG: flag})
        raw = _onto(ct, _raw([_mission("event_love_09_01")], records, {
            "EVENT_SCHEDULE": {name: live}}), known)
        return ct._event_missions(raw, name, live, NOW)

    # The client states the ladder's size.
    ladder = {name: (21, 0, 1)}
    for step, flag, want, why in (
            (None, 0, ("0/21", ct.TODO),
             "a track with no claim yet, and so no record"),
            (7, 0, ("7/21", ct.TODO), "a track seven steps in"),
            # **At the top of its ladder it stays a floor.** Read as the
            # steps claimed, a full `reward_step` means finished; read as
            # the track's size, every track sits there from its first
            # claim. Only the game's flag tells them apart.
            (21, 0, ("21/21", ct.FLOOR),
             "a track at the top of its ladder with no flag"),
            (21, ct.EVENT_DONE_VALUE, ("21/21", ct.DONE),
             "a flagged track")):
        got = event(ladder, step, flag)
        if got != [want]:
            out.append(f"{why} reads {got!r}, not {[want]!r}. See "
                       f"`_client_steps`.")
    got = event({name: (21, 1, 1)}, 21)
    if got != [("21/22", ct.FINAL_WAITING)]:
        out.append(f"a track at its top with a final reward to come reads "
                   f"{got!r}, not 21/22 waiting.")

    # One the client does not hold reads off its record alone.
    got = event({}, 7)
    if got != [("7/7" + ct.UNKNOWN_MORE, ct.FLOOR)]:
        out.append(
            f"a step track seven steps in reads {got!r}. Its one mission "
            f"row accumulates a score and is never itself claimed, so read "
            f"as a mission the event is 0/1+? for its whole run; the steps "
            f"are on the record.")
    got = event({}, 7, ct.EVENT_DONE_VALUE)
    if got != [("7/7", ct.DONE)]:
        out.append(f"a flagged step track reads {got!r}, not 7/7 done.")
    got = event({"event_schedule_love_1": (21, 0, 1),
                 "event_schedule_love_2": (21, 0, 1)}, 7)
    if got != [(ct.EXPECTED_VALUE + "7/21", ct.TODO)]:
        out.append(
            f"a step track whose family the client holds at 21 twice reads "
            f"{got!r}, not ~7/21.")

    # A record with no steps on it is not a step track: the bartender's
    # final reward wrote (0, 0, 1).
    raw = _raw([_mission("event_bartender_1_01_01", claimed=True)],
               [{"res_id": "event_bartender_1", "reward_step": 0,
                 "version": 0, ct.EVENT_DONE_FLAG: ct.EVENT_DONE_VALUE}])
    if ct._step_records(raw, "event_bartender_01"):
        out.append("a final reward's (0, 0, 1) record read as a step track.")
    return out


def _no_row_yet(ct):
    """An event the client holds reads 0 of its total before the game
    issues its first row, and one it does not reads nothing."""
    import game_client as gc
    out = []
    live = {"start_time": NOW - DAY, "end_time": NOW + 10 * DAY}
    name = "event_schedule_probe_2"

    def event(known, raw=None, records=()):
        raw = _raw(records=records) if raw is None else raw
        raw["event_schedules"] = {"EVENT_SCHEDULE": {name: live}}
        return ct._event_missions(_onto(ct, raw, known), name, live, NOW)

    for known, want, why in (
            ({name: (6, 1, 0)}, [("0/7", ct.TODO)],
             "six rewards and a final one"),
            ({name: (21, 0, 1)}, [("0/21", ct.TODO)], "a step track"),
            ({}, [], "an event the client does not hold")):
        got = event(known)
        if got != want:
            out.append(f"{why}, no row issued yet, reads {got!r}, not "
                       f"{want!r}: the game issues a row once something "
                       f"counts toward it.")
    got = event({name: (6, 1, 0)}, raw={})
    if got != []:
        out.append(f"a snapshot with no mission table reads {got!r}: a "
                   f"missing table is not nothing done.")
    got = event({name: (6, 1, 0)}, records=[{
        "res_id": "event_probe_2", "reward_step": 0, "version": 0,
        ct.EVENT_DONE_FLAG: ct.EVENT_DONE_VALUE}])
    if got != [("7/7", ct.DONE)]:
        out.append(f"an event the game calls finished, its rows gone, "
                   f"reads {got!r}, not 7/7 done.")
    gc.use({"payment_events": {name: {
        "define": "payment_define_99", "item": 1, "tiers": [["t_1", 1]]}}})
    try:
        got = event({name: (1, 0, 0)})
    finally:
        gc.use(None)
    if got != []:
        out.append(f"a payment event whose claims the snapshot lacks reads "
                   f"{got!r}: its tiers are not missions, and 0 of them is "
                   f"a claim nothing made.")
    return out


def _one_mission_goals(ct):
    """An event of one mission done N times reads the times, as the
    game's screen does, and is done only once its reward is claimed."""
    out = []
    live = {"start_time": NOW - DAY, "end_time": NOW + 10 * DAY}
    name, older = "event_chaos_assault_season_1", "event_chaos_assault_1"
    known = {name: (1, 0, 0), older: (3, 0, 1)}

    def event(score=None, claimed=False, asked=name):
        rows = []
        if score is not None:
            rows = [dict(_mission(name, issued=NOW - 9, claimed=claimed),
                         score=score)]
        raw = _onto(ct, _raw(rows, schedules={
            "EVENT_SCHEDULE": {name: live, older: live}}), known, {name: 12})
        return ct._event_missions(raw, asked, live, NOW)

    for score, claimed, want, why in (
            (None, False, ("0/12", ct.TODO), "no row issued yet"),
            (5, False, ("5/12", ct.TODO), "five of twelve done"),
            (12, False, ("12/12", ct.TODO), "the reward waiting"),
            (15, False, ("12/12", ct.TODO), "a score past the goal"),
            (12, True, ("12/12", ct.DONE), "the reward claimed")):
        got = event(score, claimed)
        if got != [want]:
            out.append(f"a mission done twelve times, {why}, reads {got!r}, "
                       f"not {[want]!r}. See `_goal_progress`.")
    # The two share a normalised key (`_names_season`).
    got = event(asked=older)
    if got != [("0/3", ct.TODO)]:
        out.append(f"the older Sortie event reads {got!r}, not 0/3: the "
                   f"newer one's goal is not its own.")
    return out


def _numbering(ct):
    """A page not numbered 1..n is still being issued."""
    out = []
    # A Node List's first login held tasks `_2` and `_4` of four days:
    # a grid of at least four tasks, not two. It read `0/9` of its 26.
    # Each task issued across the days in one batch: the shape a grid
    # is read from.
    early = _raw([_mission("event_node_30115_%d_%d" % (day, task),
                           issued=NOW - task)
                  for day in range(2, 6) for task in (2, 4)])
    rows = ct._event_mission_rows(dict(early, event_schedules={
        "EVENT_NODELIST_PAGE": {"event_nodelist_007": {
            "start_time": NOW - 3 * DAY, "end_time": NOW + 9 * DAY}}}),
        "event_nodelist_007")
    if ct._grid_total(rows) is not None:
        out.append(
            f"a grid of tasks `_2` and `_4` answered "
            f"{ct._grid_total(rows)!r}. Holes in a page's numbering are "
            f"tasks not issued yet, so the shape is not known.")
    if ct._rows_known(rows) != 12:
        out.append(
            f"tasks `_2` and `_4` of four days count as "
            f"{ct._rows_known(rows)} rows known, not 12: each `_3` "
            f"between them exists. What is below the lowest, `_1`, is "
            f"not certain to and is not counted.")
    # The bartender's first batch, `_03_02` and `_03_03` in one second:
    # not a page issued whole, its `_01` missing.
    first = [_mission("event_bartender_1_03_%02d" % n, issued=NOW - DAY)
             for n in (2, 3)]
    if ct._page_totals(first) != (0, 2):
        out.append(
            f"a page holding `_02` and `_03` in one batch counts "
            f"{ct._page_totals(first)!r} as (whole, trickling), not "
            f"(0, 2). Its `_01` is not issued yet.")
    whole = [_mission("event_bartender_1_03_%02d" % n, issued=NOW - DAY)
             for n in (1, 2, 3)]
    if ct._page_totals(whole) != (3, 0):
        out.append(f"a page numbered `_01` to `_03` in one batch counts "
                   f"{ct._page_totals(whole)!r}, not (3, 0).")
    # Node List pages start at 2: the DAYS need no 1, only no hole.
    days = [_mission("event_node_30115_%d_%d" % (day, task),
                     issued=NOW - task)
            for day in range(2, 6) for task in range(1, 6)]
    if ct._grid_total(days) != 20:
        out.append(f"days 2 to 5 of five tasks each make a grid of "
                   f"{ct._grid_total(days)!r}, not 20.")
    return out


def _family_corroborates(ct):
    """A total the family agrees on, reached, reads LIKELY_DONE."""
    out = []
    live = {"start_time": NOW - 5 * DAY, "end_time": NOW + 10 * DAY}
    name = "event_schedule_probe_9"
    agree = {"event_schedule_probe_1": (6, 0, 0),
             "event_schedule_probe_2": (6, 0, 0)}

    def event(known, claimed, held=6, batch=True):
        missions = [_mission("event_probe_9_%d" % n, claimed=n <= claimed,
                             issued=NOW - DAY if batch else NOW - n)
                    for n in range(1, held + 1)]
        raw = _onto(ct, _raw(missions, schedules={
            "EVENT_SCHEDULE": {name: live}}), known)
        return ct._event_missions(raw, name, live, NOW), raw

    # A page issued whole, six rows, and a family of sixes.
    got, raw = event(agree, claimed=6)
    if got != [("6/6", ct.LIKELY_DONE)]:
        out.append(
            f"six rows issued whole, all claimed, in a family of sixes "
            f"read {got!r}, not 6/6 likely done. Two sources saying one "
            f"total is the evidence a floor waits two days for.")
    asked = _asked(ct, raw, name, got)
    if asked != (6, 6, False):
        out.append(
            f"a likely-finished row asked {asked!r} where it should ask "
            f"Finished? at 6/6: other instalments are speaking for it, "
            f"and only the person who can see the game can say.")
    got, _raw_rows = event(agree, claimed=5)
    if got != [("5/6", ct.FLOOR)]:
        out.append(f"a row short of the agreed total reads {got!r}, not "
                   f"5/6 on the floor.")
    # Rows trickling in: the family speaks, marked as the family's.
    got, _raw_rows = event(agree, claimed=6, batch=False)
    if got != [(ct.EXPECTED_VALUE + "6/6", ct.LIKELY_DONE)]:
        out.append(
            f"six trickled rows, all claimed, in a family of sixes read "
            f"{got!r}, not ~6/6 likely done: every row the family says "
            f"the event holds is in hand.")
    # A family paying a final reward: the final is what is left.
    finals = dict.fromkeys(agree, (6, 1, 0))
    got, _raw_rows = event(finals, claimed=6)
    if got != [("6/7", ct.FINAL_WAITING)]:
        out.append(f"a family paying a final reward left {got!r}, not "
                   f"6/7 waiting on it.")
    # A family that does not repeat itself says nothing.
    got, _raw_rows = event({"event_schedule_probe_1": (6, 0, 0)}, claimed=6)
    if got != [("6/6", ct.FLOOR)]:
        out.append(f"one instalment in the client read {got!r} as "
                   f"corroboration, not 6/6 on the floor.")
    # A step track never: `reward_step` tops its ladder either way.
    track = _onto(ct, _raw([_mission("event_love_09_01")], [{
        "res_id": "event_season_love_9", "reward_step": 21, "version": 3,
        ct.EVENT_DONE_FLAG: 0}], {"EVENT_SCHEDULE": {
            "event_schedule_love_9": live}}),
        {"event_schedule_love_1": (21, 0, 1),
         "event_schedule_love_2": (21, 0, 1)})
    got = ct._event_missions(track, "event_schedule_love_9", live, NOW)
    if any(state == ct.LIKELY_DONE for _w, state in got):
        out.append(f"a step track at the top of its ladder read {got!r}. "
                   f"Its `reward_step` is there from the first claim "
                   f"under one reading of the field.")
    return out


def _split_trials(ct):
    """A trial is as many rewards as the client gives it slots: two
    ★4s and a ★5 apart read 2/2 and 1/1, not against three a banner."""
    import game_client as gc
    out = []
    live = {"start_time": NOW - DAY, "end_time": NOW + 20 * DAY}
    raw = {"combat_trial_entities": [
        {"event_combatant_trial_slot_id": slot, "complete_time": NOW - 60}
        for slot in ("combatant_trial_1040", "combatant_trial_1056",
                     "combatant_trial_30134")]}
    try:
        gc.use({"trial_slots": {
            "event_combatant_trial_18_1": ["combatant_trial_1040",
                                           "combatant_trial_1056"],
            "event_combatant_trial_18_2": ["combatant_trial_30134"]}})
        for name, want in (("event_combatant_trial_18_1", "2/2"),
                           ("event_combatant_trial_18_2", "1/1")):
            got = ct._event_trials(raw, name, live, NOW)
            if got != [(want, ct.DONE)]:
                out.append(
                    f"{name}, every slot claimed, read {got!r}, not "
                    f"{want} done. A trial is as many rewards as the "
                    f"client lists slots for it (`game_client.trial_"
                    f"slots`); padding it to three a banner leaves a "
                    f"finished trial red.")
    finally:
        gc.use(None)
    return out


def _countdown(ct):
    """A countdown check-in reads days claimed against its days, the
    client's or one a day of its window, green once all are claimed."""
    out = []
    live = {"start_time": NOW - 14 * DAY, "end_time": NOW + DAY}

    def read(reached, claimed, known):
        raw = _onto(ct, {
            "event_schedules": {"LOBBY_COUNTDOWN": {
                "countdown_attendance_1st": live}},
            "issued_limit_entities": {
                "1st_countdown": {"usable_time": live["start_time"],
                                  "expire_time": live["end_time"],
                                  "vs1": str(list(range(reached))),
                                  "vs2": str(list(range(claimed)))},
                "other_limit": {"usable_time": 1, "expire_time": 2,
                                "vs1": "[0]", "vs2": "[]"}}}, known)
        return ct._event_countdown(raw, "countdown_attendance_1st", live, NOW)

    client = {"countdown_attendance_1st": (15, 0, 0)}
    for reached, claimed, known, want in (
            (15, 15, client, ("15/15", ct.DONE)),
            (15, 14, client, ("14/15", ct.TODO)),
            (14, 14, client, ("14/15", ct.CYCLE_DONE)),
            (15, 15, None, (ct.EXPECTED_VALUE + "15/15", ct.DONE))):
        got = read(reached, claimed, known)
        if got != [want]:
            out.append(
                f"a countdown with {reached} days reached and {claimed} "
                f"claimed read {got!r}, not {want!r}"
                f"{'' if known else ' without the client'}. Its record "
                f"is the issued-limit row on its own window, its days "
                f"the client's else its window's, worked out.")
    return out


def _payment_events(ct):
    """A payment event's tiers claimed against the client's tiers: red
    with enough tokens for one unclaimed, orange with too few, green
    with every tier claimed."""
    import game_client as gc
    out = []
    tiers = [["payment_reward_01_%02d" % n, points]
             for n, points in enumerate((300, 1000, 2000), start=1)]

    def read(tokens, filed, latest=None):
        raw = {"inventory": {"items": [{"res_id": 3930006,
                                        "amount": tokens}]},
               ct.PAYMENT_CLAIMS_FIELD: {"payment_event_01": {
                   tier: {"reward_id": tier, "complete_time": NOW}
                   for tier in filed}}}
        if latest:
            raw[ct.PAYMENT_CLAIM_FIELD] = {"define_id": "payment_event_01",
                                           "reward_id": latest,
                                           "complete_time": NOW}
        return ct._event_missions(raw, "payment_event_01", {}, NOW)

    try:
        gc.use({"payment_events": {"payment_event_01": {
            "define": "payment_event_01", "item": 3930006, "tiers": tiers}}})
        first = tiers[0][0]
        for tokens, filed, latest, want, why in (
                (600, [first], None, ("1/3", ct.CYCLE_DONE),
                 "too few tokens for the next tier is nothing to do yet"),
                (1200, [first], None, ("1/3", ct.TODO),
                 "enough tokens for an unclaimed tier is a reward waiting"),
                (600, [], first, ("1/3", ct.CYCLE_DONE),
                 "a claim made in the session counts before the next "
                 "login files it"),
                (2400, [t for t, _p in tiers], None, ("3/3", ct.DONE),
                 "every tier claimed is finished")):
            got = read(tokens, filed, latest)
            if got != [want]:
                out.append(f"the Exchange at {tokens} tokens with "
                           f"{filed or latest} claimed read {got!r}, not "
                           f"{want!r}: {why}.")
    finally:
        gc.use(None)
    return out


def _payment_stalls(ct):
    """A payment event two days without a tier claimed, short of its
    last, sorts above every other event; one claimed in the last two
    days, or every tier claimed, does not."""
    import game_client as gc
    out = []
    tiers = [["payment_reward_01_01", 300], ["payment_reward_01_02", 1000]]
    window = {"start_time": NOW - 10 * DAY, "end_time": NOW + 30 * DAY}

    def first_row(claimed_at, every=False):
        filed = {"payment_reward_01_01": {"complete_time": claimed_at}}
        if every:
            filed["payment_reward_01_02"] = {"complete_time": claimed_at}
        raw = {"event_schedules": {"EVENT_SCHEDULE": {
                   "payment_event_01": window,
                   # Owed, and ending sooner: first by the usual order.
                   "event_other_1": {"start_time": NOW - DAY,
                                     "end_time": NOW + DAY}}},
               ct.PAYMENT_CLAIMS_FIELD: {"payment_event_01": filed},
               "mission_entities": {"event_other_1_1": _mission(
                   "event_other_1_1", NOW - DAY)}}
        return ct.event_rows(raw, NOW)[0][0]

    try:
        gc.use({"payment_events": {"payment_event_01": {
            "define": "payment_event_01", "item": 3930006, "tiers": tiers}}})
        for claimed_at, every, top, why in (
                (NOW - 3 * DAY, False, True,
                 "three days since its last claim is stalled"),
                (NOW - DAY, False, False,
                 "a tier claimed yesterday is not stalled"),
                (NOW - 3 * DAY, True, False,
                 "every tier claimed is finished, not stalled")):
            got = first_row(claimed_at, every) == (
                ct.EVENT_KEY_PREFIX + "payment_event_01")
            if got != top:
                out.append(f"the Exchange {'was' if got else 'was not'} "
                           f"sorted to the top: {why}.")
    finally:
        gc.use(None)
    return out


def _done_for_the_day_order(ct):
    """Owed first; then a row done for the day (orange), whatever its
    deadline; then the finished and the ones answered `Finished?`, an
    orange row answered so among them."""
    import game_client as gc
    out = []

    def window(days):
        return {"start_time": NOW - DAY, "end_time": NOW + days * DAY}

    raw = {"event_schedules": {"EVENT_SCHEDULE": {
               "event_owed_1": window(20),
               "payment_event_01": window(30),
               "event_schedule_1st_year_1": window(2),
               "event_free_gacha_2": window(3)}},
           # Every pull issued so far taken: done for the day, but
           # answered `Finished?` below.
           ct.FREE_PULLS_FIELD: [{"res_id": "free_gacha_002",
                                  "gacha_count": 60, "issued_count": 60}],
           "mission_entities": {"event_owed_1_1": _mission(
               "event_owed_1_1", NOW - DAY)},
           # A tier claimed an hour ago and too few tokens for the next.
           ct.PAYMENT_CLAIMS_FIELD: {"payment_event_01": {
               "payment_reward_01_01": {"complete_time": NOW - 3600}}},
           ct.GIFT_CLAIMS_FIELD: {"event_login_reward_1": {
               "event_login_reward_1_1": {"complete_time": NOW}}},
           ct.EVENT_FINISHED_FIELD: frozenset({"event_free_gacha_2"})}
    want = ["event_owed_1", "payment_event_01",
            "event_schedule_1st_year_1", "event_free_gacha_2"]
    try:
        gc.use({"payment_events": {"payment_event_01": {
                    "define": "payment_event_01", "item": 3930006,
                    "tiers": [["payment_reward_01_01", 300],
                              ["payment_reward_01_02", 1000]]}},
                "login_rewards": {"event_schedule_1st_year_1": {
                    "define": "event_login_reward_1",
                    "rewards": ["event_login_reward_1_1"]}},
                "free_gachas": {"event_free_gacha_2": {
                    "id": "free_gacha_002", "pulls": 70}}})
        got = [key[len(ct.EVENT_KEY_PREFIX):]
               for key, _label, _widest in ct.event_rows(raw, NOW)]
        if got != want:
            out.append(f"the Events sorted {got!r}, not {want!r}: owed, "
                       f"then done for the day, then finished or answered "
                       f"`Finished?`, each by deadline.")
    finally:
        gc.use(None)
    return out


def _gifts_and_free_pulls(ct):
    """A gift page reads its gifts claimed against the client's; free
    Rescues read the pulls taken against every pull the event issues,
    red with pulls issued and not taken and orange with none."""
    import game_client as gc
    out = []
    try:
        gc.use({"login_rewards": {"event_schedule_1st_year_1": {
                    "define": "event_login_reward_1",
                    "rewards": ["event_login_reward_1_%d" % n
                                for n in (1, 2, 3)]}},
                "free_gachas": {"event_free_gacha_2": {
                    "id": "free_gacha_002", "pulls": 70}}})
        for filed, want in (
                (["event_login_reward_1_1"], ("1/3", ct.TODO)),
                (["event_login_reward_1_%d" % n for n in (1, 2, 3)],
                 ("3/3", ct.DONE))):
            raw = {ct.GIFT_CLAIMS_FIELD: {"event_login_reward_1": {
                gift: {"complete_time": NOW} for gift in filed}}}
            got = ct._event_missions(raw, "event_schedule_1st_year_1", {},
                                     NOW)
            if got != [want]:
                out.append(f"the Carnival's gifts with {len(filed)} claimed "
                           f"read {got!r}, not {want!r}.")
        for taken, issued, want in ((50, 60, ("50/70", ct.TODO)),
                                    (60, 60, ("60/70", ct.CYCLE_DONE)),
                                    (70, 70, ("70/70", ct.DONE))):
            raw = {ct.FREE_PULLS_FIELD: [{"res_id": "free_gacha_002",
                                          "gacha_count": taken,
                                          "issued_count": issued}]}
            got = ct._event_missions(raw, "event_free_gacha_2", {}, NOW)
            if got != [want]:
                out.append(f"free Rescues {taken} taken of {issued} issued "
                           f"read {got!r}, not {want!r}.")
    finally:
        gc.use(None)
    return out


def _trauma_codes(ct):
    """A Trauma Code reads its rewards and sticker claimed against the
    client's; a reward behind a battle not open yet leaves it orange,
    every reward claimed waits on the sticker; and the schedules that
    open its battles are no rows of their own."""
    import game_client as gc
    out = []
    rewards = [["trauma_code_06_01", None], ["trauma_code_06_02", None],
               ["trauma_code_06_03", "schedule_trc_30134_e_1"]]
    window = {"start_time": NOW - DAY, "end_time": NOW + 30 * DAY}

    def read(claimed, sticker=0, gate_opens=NOW - 3600):
        raw = {"event_schedules": {"EVENT_TRAUMA_CODE": {
                   "schedule_trc_30134": window,
                   "schedule_trc_30134_e_1": {"start_time": gate_opens,
                                              "end_time": NOW + 30 * DAY}}},
               ct.TRAUMA_CLAIMS_FIELD: {"evn_trc_30134_1": {
                   reward: {"complete_time": NOW} for reward in claimed}},
               ct.TRAUMA_CODES_FIELD: [{"res_id": "trc_30134",
                                        "unlock_state": 1,
                                        "event_achieve_state": sticker}]}
        return raw, ct._event_trauma(raw, "schedule_trc_30134", window, NOW)

    first_two = ["trauma_code_06_01", "trauma_code_06_02"]
    every = first_two + ["trauma_code_06_03"]
    try:
        gc.use({"trauma_codes": {"schedule_trc_30134": {
            "event": "evn_trc_30134_1", "code": "trc_30134",
            "rewards": rewards, "final": 1}}})
        for claimed, sticker, opens, want, why in (
                (["trauma_code_06_02"], 0, NOW - 3600, ("1/4", ct.TODO),
                 "a reward open and unclaimed is to do"),
                (first_two, 0, NOW + 3600, ("2/4", ct.CYCLE_DONE),
                 "the one reward left is behind a battle not open yet"),
                (first_two, 0, NOW - 3600, ("2/4", ct.TODO),
                 "the battle has opened"),
                (every, 0, NOW - 3600, ("3/4", ct.FINAL_WAITING),
                 "every reward claimed waits on the sticker"),
                (every, 1, NOW - 3600, ("4/4", ct.DONE),
                 "the sticker taken is finished")):
            raw, got = read(claimed, sticker, opens)
            if got != [want]:
                out.append(f"a Trauma Code read {got!r}, not {want!r}: "
                           f"{why}.")
        rows = [key for key, _label, _widest in ct.event_rows(raw, NOW)]
        if rows != [ct.EVENT_KEY_PREFIX + "schedule_trc_30134"]:
            out.append(f"a Trauma Code listed {rows!r}. The schedule that "
                       f"opens one of its battles is part of it, not an "
                       f"event of its own.")
    finally:
        gc.use(None)
    return out


def _chapter_stars(ct):
    """A story chapter's row: open from its day to the season's end,
    the stars earned out of the client's total else thirty, green only
    with every reward claimed, and never asked `Finished?`."""
    import game_client as gc
    out = []
    season = {"start_time": NOW - 30 * DAY, "end_time": NOW + 40 * DAY}
    stars = ["star_%d" % n for n in range(1, 5)]

    def raw_with(earned=(), moved=(), login=None, doc=None, listed=()):
        disaster, nodelist = ct.STARS_EARNED_FIELDS.values()
        raw = {"event_schedules": {
                   "DISASTER_SEASON": {"disaster_s05": season},
                   # A Node List three days in: its second chapter, a
                   # day in, is open, its third not.
                   "EVENT_NODELIST_PAGE": {"event_nodelist_008": {
                       "start_time": NOW - 3 * DAY,
                       "end_time": NOW + 10 * DAY}}},
               disaster: {"disaster_s05": {
                   star: {"score": 1} for star in earned}},
               nodelist: {"event_nodelist_008": {
                   star: {"score": 1} for star in listed}},
               ct.STARS_MOVED_FIELD: {star: {"score": 1} for star in moved}}
        if login is not None:
            raw["chapter_reward_entities"] = [
                {"res_id": "disaster_s05_01", "count": login}]
        if doc is not None:
            raw["reward_entities"] = [{"res_id": "hyper_18", "count": 26},
                                      {"res_id": "disaster_s05_01",
                                       "count": doc}]
        return raw

    def read(raw, chapter="disaster_s05_01"):
        return ct._event_stars(raw, chapter, {}, NOW)

    try:
        def chapter(owner, group, opens, held, total):
            return {"owner": owner, "group": group, "opens": opens,
                    "stars": held, "total": total}

        gc.use({"story_stars": {
            "disaster_s05_01": chapter("disaster_s05", "DISASTER_SEASON",
                                       21, stars, 4),
            "disaster_s05_02": chapter("disaster_s05", "DISASTER_SEASON",
                                       42, [], None),
            "event_chapter_30075_02": chapter(
                "event_nodelist_008", "EVENT_NODELIST_PAGE", 2,
                ["node_star_1", "node_star_2"], 2),
            "event_chapter_30075_03": chapter(
                "event_nodelist_008", "EVENT_NODELIST_PAGE", 4,
                ["node_star_3"], 1)}})
        for raw, want, why in (
                (raw_with(), ("0/4", ct.TODO), "nothing earned"),
                (raw_with(stars[:1], stars[1:2]), ("2/4", ct.TODO),
                 "the login's and a clear's stars both count"),
                (raw_with(stars), ("4/4", ct.TODO),
                 "every star earned and no reward claimed is not done"),
                (raw_with(stars, login=2), ("4/4", ct.TODO),
                 "a reward left to claim is not done"),
                (raw_with(stars, login=4), ("4/4", ct.DONE),
                 "every reward claimed at login is done"),
                (raw_with(stars, doc=4), ("4/4", ct.DONE),
                 "a claim in the session is done")):
            got = read(raw)
            if got != [want]:
                out.append(f"a chapter's stars read {got!r}, not {want!r}: "
                           f"{why}.")
        got = read(raw_with(login=5), "disaster_s05_02")
        if got != [("0/%d" % ct.STORY_STARS_FALLBACK, ct.TODO)]:
            out.append(f"a chapter with no ladder in the client read "
                       f"{got!r}: its total falls back, and another "
                       f"chapter's claim is not its own.")
        got = read(raw_with(listed=["node_star_1"], moved=["node_star_2"]),
                   "event_chapter_30075_02")
        if got != [("2/2", ct.TODO)]:
            out.append(f"a Node List chapter's stars read {got!r}, not "
                       f"'2/2': its list's login table and a clear's stars "
                       f"both count.")

        # Only this probe's chapters: the shipped table's own sit beside
        # them, the game's real Node List among them.
        mine = {"disaster_s05_01", "disaster_s05_02",
                "event_chapter_30075_02", "event_chapter_30075_03"}

        def chapter_rows(raw):
            return sorted(key[len(ct.EVENT_KEY_PREFIX):] for key, _l, _w
                          in ct.event_rows(raw, NOW)
                          if key[len(ct.EVENT_KEY_PREFIX):] in mine)

        rows = chapter_rows(raw_with())
        if rows != ["disaster_s05_01", "event_chapter_30075_02"]:
            out.append(f"the Events listed {rows!r} on a season's day 30 "
                       f"and a Node List's day 3: a chapter gets its row "
                       f"on the day it opens.")
        over = raw_with()
        for group, owner in (("DISASTER_SEASON", "disaster_s05"),
                             ("EVENT_NODELIST_PAGE", "event_nodelist_008")):
            over["event_schedules"][group][owner] = {
                "start_time": NOW - 90 * DAY, "end_time": NOW - DAY}
        if chapter_rows(over):
            out.append("a chapter kept its row past its owner's end.")
        got = dict(ct._readings(raw_with(), NOW))
        left = got.get(ct.EVENT_KEY_PREFIX + "disaster_s05_01") or [()]
        if left[-1][:1] != (ct.countdown_words(40 * DAY),):
            out.append(f"a chapter's row counted down {left!r}, not the "
                       f"season's end.")
        reading = [("4/4", ct.TODO), ("2d", ct.LATER)]
        if _asked(ct, raw_with(), "disaster_s05_01", reading):
            out.append("a chapter with rewards to claim was asked "
                       "`Finished?`. Its claims say when it is done.")
    finally:
        gc.use(None)
    return out


def _unread_rows_asked(ct):
    """A row with nothing read but its deadline is asked `Finished?`."""
    out = []
    raw = _onto(ct, _raw())
    deadline = ("2d", ct.LATER)
    asked = _asked(ct, raw, "event_collab_coupon", [deadline])
    if asked != ct.NOTHING_READ + (False,):
        out.append(
            f"a row reading its deadline alone was asked {asked!r}, not "
            f"{ct.NOTHING_READ + (False,)!r}. With nothing read it has "
            f"no other way to be done, so it is asked.")
    if _asked(ct, raw, "event_collab_coupon", [("1/7", ct.TODO), deadline]):
        out.append("a row with rewards left to claim was asked whether it "
                   "is finished.")
    return out


def run():
    add_source_to_path()
    from views import checklist as ct

    failures = []
    for probe in (_node_lists, _earlier_instalments, _season_namesakes,
                  _client_totals,
                  _one_instalment_votes_once, _final_rewards, _step_tracks,
                  _no_row_yet, _one_mission_goals,
                  _numbering, _family_corroborates, _split_trials,
                  _countdown, _payment_events, _payment_stalls,
                  _done_for_the_day_order,
                  _gifts_and_free_pulls, _trauma_codes, _chapter_stars,
                  _unread_rows_asked):
        failures.extend(probe(ct))
    return failures


# What this check must catch, for `checks/faults.py`.
FAULTS = [
    ("nothing read before the first row", "views.checklist:_event_progress",
     "        if (client is None or name in",
     "        if (True or name in", "no row issued yet, reads"),
    ("a missing mission table read as nothing done",
     "views.checklist:_event_progress",
     "                or not isinstance((raw or {}).get(PASS_MISSION_FIELD),\n"
     "                                  dict)", "",
     "missing table is not nothing done"),
    ("a payment event's tiers read as missions",
     "views.checklist:_event_progress",
     "name in game_client.known_payment_events()", "False",
     "its tiers are not missions"),
    ("a finished event with no rows at 0", "views.checklist:_event_progress",
     "if not client[2] and _event_finished(raw, name):", "if False:",
     "calls finished, its rows gone"),
    ("a goal counted as one reward", "views.checklist:_event_progress",
     "if goal and len(rows) <= 1:", "if False:", "done twelve times"),
    ("a goal reached taken for claimed", "views.checklist:_goal_progress",
     "    return [(\"%d/%d\" % (done, goal), TODO)]",
     "    return [(\"%d/%d\" % (done, goal), _done(done >= goal))]",
     "the reward waiting, reads"),
    ("a namesake's goal taken", "views.checklist:event_totals_onto",
     "if goal and client[name] == (1, 0, 0):", "if goal:",
     "the newer one's goal is not its own"),
    ("a namesake's rows taken", "views.checklist:_names_season",
     "return SEASON_WORD not in str(event).split(\"_\") \\\n"
     "        or SEASON_WORD in str(res_id).split(\"_\")",
     "return True", "differ by the word"),
    ("a record's own `season` refused", "views.checklist:_names_season",
     "return SEASON_WORD not in str(event).split(\"_\") \\\n"
     "        or SEASON_WORD in str(res_id).split(\"_\")",
     "return (SEASON_WORD in str(event).split(\"_\")) "
     "== (SEASON_WORD in str(res_id).split(\"_\"))",
     "is spare where only"),
    ("a trial padded to three a banner", "views.checklist:_event_trials",
     "most = len(slots) if slots else _trial_count(raw, window)",
     "most = _trial_count(raw, window)", "not 2/2 done"),
    ("the countdown unread", "views.checklist:_event_countdown",
     "    if not isinstance(window, dict):\n        return []",
     "    return []", "not ('15/15'"),
    ("the session's claim ignored", "views.checklist:_filed_claims",
     "claimed.add(latest.get(\"reward_id\"))", "pass",
     "counts before the next login"),
    ("a stalled Exchange left in place", "views.checklist:event_rows",
     "found.append((not _stalled(raw, name, window, now),",
     "found.append((True,", "was not sorted to the top"),
    ("a stall's clock ignoring the claims", "views.checklist:_stalled",
     "since = max(stamps + [", "since = max([", "was sorted to the top"),
    ("a day done sorted with the finished", "views.checklist:_event_rank",
     "return 1 if any(", "return 2 if any(", "the Events sorted"),
    ("an answered Finished? sorted with the days done",
     "views.checklist:_event_rank",
     "    if str(name) in ((raw or {}).get(EVENT_FINISHED_FIELD) or ()):\n"
     "        return 2\n", "", "the Events sorted"),
    ("a chapter green on its stars alone",
     "views.checklist:_event_stars", "_done(claimed >= total)",
     "_done(max(earned, claimed) >= total)", "is not done"),
    ("a clear's stars not counted", "views.checklist:_event_stars",
     "(raw or {}).get(STARS_MOVED_FIELD) or {})", "{})",
     "both count"),
    ("a chapter's total not falling back",
     "views.checklist:_event_stars",
     "total = total or STORY_STARS_FALLBACK", "total = total or 1",
     "no ladder in the client"),
    ("a chapter listed before it opens",
     "views.checklist:_open_chapters",
     "if opens <= now:", "if opens:", "a chapter gets its row"),
    ("a Node List's chapters unread", "views.checklist:_event_stars",
     "earned_field = STARS_EARNED_FIELDS.get(group)",
     "earned_field = STARS_EARNED_FIELDS['DISASTER_SEASON']",
     "a Node List chapter's stars read"),
    ("a chapter asked Finished?",
     "ui.tabs.checklist_tab:ChecklistTab._mark_finished",
     "not_asked |= set(game_client.known_story_stars())", "pass",
     "was asked `Finished?`"),
    ("gifts unread", "views.checklist:_event_missions",
     "_gift_progress(raw, name)\n", "[]\n", "Carnival's gifts"),
    ("free pulls issued counted as taken",
     "views.checklist:_free_pull_progress",
     "TODO if issued > taken else CYCLE_DONE", "CYCLE_DONE",
     "free Rescues 50 taken"),
    ("a Trauma Code's gates ignored", "views.checklist:_gate_open",
     "    if gate is None:\n        return True",
     "    return True", "not open yet"),
    ("a Trauma Code's sticker not waited on",
     "views.checklist:_event_trauma",
     "FINAL_WAITING if final and not sticker else DONE", "DONE",
     "waits on the sticker"),
    ("a battle's gate listed as an event", "views.checklist:event_rows",
     "            if group in GATED_GROUPS and any(",
     "            if False and any(", "opens one of its battles"),
    ("tokens never enough", "views.checklist:_payment_progress",
     "held >= tokens for tier", "held > 10 ** 9 + tokens for tier",
     "a reward waiting"),
    ("a row with no reading not asked", "ui.tabs.checklist_tab:"
     "ChecklistTab._mark_finished", "else NOTHING_READ)", "else None)",
     "was asked None"),
    ("a deadline taken for a reading", "ui.tabs.checklist_tab:"
     "ChecklistTab._mark_finished",
     "read = [s for s in segments if s[1] not in DEADLINE_STATES]",
     "read = segments", "was asked None"),
]
