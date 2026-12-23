"""When a Galactic Disaster season's content opens, part by part.

A season's schedule names one window and no part. The game client says
how many days into it each Supply Store page opens, and with a page its
part (`game_client.season_part_days`), and when each half of the Great
Rift runs. A date read wrong hides nothing: the shop stands shut, the
weekly rows read `Not open`, or a run is filed under another part, each a
plausible answer.

1. **Day 0 is a day.** A season can open with its schedule, with no
   preseason: its first page's constant is 0, and a 0 dropped as an
   unfilled cell reads the season's first three weeks as shut. Only the
   Galactic Disaster's constants say it (`LIMITS_FROM_ZERO`).
2. **The Checklist follows**: the first page and the weekly rows from the
   first hour, the Great Rift counting down to each of its halves in no
   colour, the gap between them included, unless the week has a score.
3. **A season with a preseason keeps it**, its first page past day 0.
4. **The ended season's week is not the new one's**, both seasons' rows
   being this week's where one ends and the next opens inside a week.
5. **A past season keeps its own dates**: the client's are the live
   season's.
6. **The capture files a run under the same part**, by the same days.
7. **A run on the Disaster difficulty pays more** and speaks for none of
   the estimate's figures.

No Tk, no snapshot and no installed client needed.
"""

import datetime

from ._harness import add_source_to_path

NAME = "a season's content opens on the client's days"

DAY = 24 * 3600
SEASON = "disaster_s06"
# Season 6's window, a Wednesday to a Wednesday.
OPENS = int(datetime.datetime(2026, 12, 23, 1, tzinfo=datetime.UTC)
            .timestamp())
ENDS = int(datetime.datetime(2027, 3, 17, tzinfo=datetime.UTC).timestamp())
AT_ONCE = {"unlock_disaster_shop_1": 0, "unlock_disaster_shop_2": 21,
           "unlock_disaster_shop_3": 42, "unlock_disaster_shop_4": 63,
           "open_boss_1": 21, "period_boss_1": 21,
           "open_boss_2": 63, "period_boss_2": 21}
AFTER_THREE_WEEKS = {"unlock_disaster_shop_1": 21,
                     "unlock_disaster_shop_2": 42,
                     "unlock_disaster_shop_3": 63}


def _raw(now, score=None, rift=None):
    """A snapshot in season 6's first weeks: its window and first Sortie
    rotation, four shop pages, and season 5's rows as its last week left
    them. `score` and `rift` are season 6's own week so far."""
    import weekly_reset
    week = weekly_reset.week_index(now)
    products = {
        "%s_%02d" % (SEASON, n): {
            "price_link_item_id": 3920049, "price_count": 100,
            "link_shop_category_id": "shop_disaster", "sort": n,
            "link_shop_sub_category_id": "shop_disaster_%d" % n,
            "product_link_item_id": 3210000 + n, "product_count": 1,
            "limit_count": 5, "limit_type": "LIMIT_ACCOUNT"}
        for n in range(1, 5)}
    chaos = [{"res_id": "disaster_s05", "week_clear_score": 8000,
              "week_id": week}]
    if score is not None:
        chaos.append({"res_id": SEASON, "week_clear_score": score,
                      "week_id": week})
    standings = {"disaster_s05": {"disaster_s05_boss_02": {
        "score_week_id": week, "week_total_score": 1200000,
        "week_total_score_reward": 600000}}}
    if rift is not None:
        standings[SEASON] = {"disaster_s06_boss_01": {
            "score_week_id": week, "week_total_score": rift,
            "week_total_score_reward": 0}}
    return {
        "event_schedules": {
            "DISASTER_SEASON": {SEASON: {"start_time": OPENS,
                                         "end_time": ENDS}},
            "ASSAULT_SCHEDULE": {"assault_1_s12": {
                "start_time": OPENS, "end_time": OPENS + 21 * DAY}}},
        "shop_res_data": {"shop_disaster": products},
        "disaster_entities": chaos,
        "disaster_boss_reward_entities": standings,
    }


def _zeros(gc):
    """1: a 0 is kept where it is a day, and nowhere else."""
    out = []

    tables = {
        gc.DISASTER_CONSTANTS: [
            {"id": "unlock_disaster_shop_1", "value": "0"},
            {"id": "unlock_disaster_shop_2", "value": "21"}],
        gc.OVERCLOCK_TABLE: [
            {"id": "event_overclock_live_16", "limit_type": "LIMIT_DAY",
             "limit_count": "0"},
            {"id": "event_overclock_live_15", "limit_type": "LIMIT_DAY",
             "limit_count": "5"}]}

    class _Client:
        def rows(self, name):
            return tables[name]

    got = gc.limits(_Client())
    want = {"unlock_disaster_shop_1": 0, "unlock_disaster_shop_2": 21}
    if got.get("disaster_constants") != want:
        out.append(f"the Galactic Disaster's constants read "
                   f"{got.get('disaster_constants')}, not {want}: a first "
                   f"page opening with the schedule is day 0, and dropped it "
                   f"leaves the season undated.")
    if got.get("overclocks") != {"event_overclock_live_15": 5}:
        out.append(f"the Overclocks' caps read {got.get('overclocks')}: a 0 "
                   f"there is a cell nobody filled in, and kept it reads "
                   f"every run as over the cap.")
    gc.use({"limits": {"disaster_constants": want}})
    if gc.season_part_days() != (0, 21):
        out.append(f"the season's parts open on days "
                   f"{gc.season_part_days()}, not (0, 21): the 0 is lost "
                   f"between the client's read and what the program knows "
                   f"(`known_limits`).")
    return out


def _at_once(gc, ct):
    """2 and 4: season 6 from its first hour."""
    import shop_stock
    out = []
    gc.use({"limits": {"disaster_constants": AT_ONCE}})
    shelf = ("shop_disaster", shop_stock.ALL_SCREENS)
    for days, pages in ((0.2, 1), (20, 1), (22, 2), (45, 3), (70, 4)):
        now = OPENS + days * DAY
        raw = _raw(now)
        got = ct.shop_pages_open(shelf, "account", raw, now)
        want = {"shop_disaster_%d" % n for n in range(1, pages + 1)}
        if got != want or ct.shop_shut_for_now(shelf, "account", raw, now):
            out.append(f"{days} days into a season opening with its "
                       f"schedule, its open pages read {got}, not {want}, or "
                       f"its shop reads shut: it has no preseason.")
        said = ct._readings(raw, now)
        if said.get("chaos_progress") != [("0/8000", ct.TODO)]:
            out.append(f"{days} days in, with nothing cleared, the weekly "
                       f"Chaos row reads {said.get('chaos_progress')}, not "
                       f"0/8000 in red: season 5's 8,000 in the same week is "
                       f"its own.")
        rift = said.get("seasonal_score") or [("", "")]
        due = 21 if days < 21 else 63 if 42 <= days < 63 else None
        if due is not None:
            want = [(ct.countdown_words(OPENS + due * DAY - now), ct.UNKNOWN)]
            if rift != want:
                out.append(f"{days} days in, between the Great Rift's "
                           f"halves, its row reads {rift}, not {want}: it "
                           f"counts down to the next half.")
        elif ct.is_countdown(rift[0][0]) or not rift[0][0].startswith("0/"):
            out.append(f"{days} days in, with a half of the Great Rift "
                       f"running and nothing scored, its row reads {rift}: "
                       f"season 5's score is not this season's.")
    now = OPENS + 45 * DAY
    rift = ct._readings(_raw(now, rift=300000), now).get("seasonal_score")
    if not rift or ct.is_countdown(rift[0][0]):
        out.append(f"with a Great Rift score this week outside the halves' "
                   f"dates, its row reads {rift}: a score says it is open.")
    return out


def _after_a_preseason(gc, ct):
    """3: the same season, were its first page three weeks in."""
    import shop_stock
    out = []
    gc.use({"limits": {"disaster_constants": AFTER_THREE_WEEKS}})
    shelf = ("shop_disaster", shop_stock.ALL_SCREENS)
    now = OPENS + 5 * DAY
    raw = _raw(now)
    # A second rotation already listed would end the preseason by the
    # rotations; the client's days decide.
    raw["event_schedules"]["ASSAULT_SCHEDULE"]["assault_1_s13"] = {
        "start_time": OPENS + 4 * DAY, "end_time": OPENS + 25 * DAY}
    said = ct._readings(raw, now).get("chaos_progress")
    if not ct.shop_shut_for_now(shelf, "account", raw, now) \
            or said != [(ct.DISASTER_NOT_OPEN, ct.MUTED)]:
        out.append(f"five days into a season whose first page opens on day "
                   f"21, the shop reads open or the weekly Chaos {said}, "
                   f"not {ct.DISASTER_NOT_OPEN!r}.")
    if ct._next_disaster(raw, SEASON, None, now) != OPENS + 21 * DAY:
        out.append("in that preseason the shop's opening is not dated 21 "
                   "days into the schedule.")
    return out


def _past(gc, ct):
    """5: season 5's rounds are not season 6's days."""
    gc.use({"limits": {"disaster_constants": AT_ONCE}})
    start = int(datetime.datetime(2026, 9, 30, 1, tzinfo=datetime.UTC)
                .timestamp())
    raw = {"event_schedules": {"DISASTER_SEASON": {"disaster_s05": {
        "start_time": start, "end_time": OPENS - 3600}}}}
    got = ct._stated_rounds(raw, "disaster_s05")
    days = [datetime.datetime.fromtimestamp(t, datetime.UTC).strftime("%m-%d")
            for t in got or ()]
    if days != ["10-21", "11-11", "12-02"]:
        return [f"season 5's rounds open on {days}, not 10-21, 11-11 and "
                f"12-02: the client's days are the live season's, and read "
                f"onto an ended one they move its parts."]
    if ct.rift_windows(raw, "disaster_s05") is not None:
        return ["season 5's Great Rift is dated by season 6's days."]
    return []


def _capture():
    """6: the addon's part for a run, by the same days."""
    from capture.manager import ADDON_PATH, addon_source
    space = {}
    exec(compile(addon_source(), str(ADDON_PATH), "exec"), space)
    addon = object.__new__(space["Addon"])
    addon.event_schedules = _raw(OPENS)["event_schedules"]
    out = []
    for given, cases in (
            ((0, 21, 42, 63), ((0.1, 1), (20, 1), (22, 2), (70, 4))),
            ((21, 42, 63), ((5, 0), (22, 1)))):
        space["SEASON_PART_DAYS"] = given
        for days, want in cases:
            got = addon._disaster_part(OPENS + days * DAY)
            if got != want:
                out.append(f"a run {days} days into a season whose parts "
                           f"open on days {given} is filed under part {got}, "
                           f"not {want}.")
    import inspect

    from capture import manager
    if "SEASON_PART_DAYS = {season_part_days!r}" \
            not in inspect.getsource(manager):
        out.append("the generated addon is handed no SEASON_PART_DAYS: "
                   "every run of a season without a preseason is filed one "
                   "part early.")
    return out


def _disaster_level():
    """7: a Disaster run beside the shipped figures."""
    import chaos_estimate as ce
    run_ = {"season": "disaster_s05", "part": 1, "closed": OPENS - 40 * DAY,
            "paid": [[17, "BOSS", "", 1, 240], [28, "BOSS", "", 1, 240],
                     [5, "BATTLE", "k5", 1, 80]],
            "marked": {"k5": 1}, "lost": None, "floors": [0, 28],
            "effects": [], "difficulty": "disaster_hard_s05_01"}
    out = []
    bosses = ce.boss_table("disaster_s05", 1, [run_])
    plain = ce.boss_table("disaster_s05", 1, [])
    marks = ce.mark_values("disaster_s05", [run_])
    if bosses != plain or marks != ce.mark_values("disaster_s05", []) \
            or ce._counted([run_]):
        out.append(f"a run on the Disaster difficulty moves the estimate's "
                   f"figures to {bosses} and {marks}: it is of the numbered "
                   f"difficulties, and Disaster pays more.")
    if ce.hard_level(run_) != 1 \
            or ce.hard_level({"difficulty": "disaster_s06_08"}) is not None:
        out.append("the list id does not tell the Disaster difficulty from "
                   "level 8.")
    numbered = dict(run_, difficulty="disaster_s05_08")
    if ce.boss_table("disaster_s05", 1, [numbered]) == plain:
        out.append("a run on level 8 paying more than the shipped figures "
                   "no longer moves them.")
    return out


def run():
    from ._harness import no_shipped_limits
    add_source_to_path()
    import game_client as gc
    from views import checklist as ct
    failures = []
    with no_shipped_limits():
        try:
            failures += _zeros(gc)
            failures += _at_once(gc, ct)
            failures += _after_a_preseason(gc, ct)
            failures += _past(gc, ct)
        finally:
            gc.use(None)
    failures += _capture()
    failures += _disaster_level()
    return failures


FAULTS = [
    ("day 0 dropped at the client's read", "game_client:limits",
     "if _stated(kind, figure)}", "if _whole(figure)}", "is day 0"),
    ("day 0 dropped from what is known", "game_client:known_limits",
     "if _stated(kind, figure)})", "if _whole(figure)})",
     "between the client's read"),
    ("every limit's 0 kept", "game_client:_stated",
     "kind in LIMITS_FROM_ZERO", "True", "a cell nobody filled in"),
    ("a preseason taken off the rotations alone",
     "views.checklist:disaster_off_season",
     "    if rounds is not None:", "    if False:", "it has no preseason"),
    ("the Great Rift dated by the second part alone",
     "views.checklist:rift_opens", "    if halves:", "    if False:",
     "counts down to the next half"),
    ("a scored week counting down", "views.checklist:_readings",
     "opens is not None and now < opens and not score:",
     "opens is not None and now < opens:", "a score says it is open"),
    ("the ended season's Chaos week read as this one's",
     "views.checklist:_chaos_progress",
     "    if season and isinstance(rows, list) and rows:", "    if False:",
     "is its own"),
    ("the ended season's Great Rift read as this one's",
     "views.checklist:_great_rift", "    if season and tables:",
     "    if False:", "is not this season's"),
    ("a past season dated by the live one's days",
     "views.checklist:_stated_rounds",
     "for rounds in (_supply_rounds(raw, name), _client_rounds(raw, name)):",
     "for rounds in (_client_rounds(raw, name), _supply_rounds(raw, name)):",
     "the client's days are the live season's"),
    ("a past season's Great Rift by the live one's days",
     "views.checklist:rift_windows", "if name in SUPPLY_ROUNDS else",
     "if False else", "dated by season 6's days"),
    ("the capture counting rotations", "capture.addon:Addon",
     "        if SEASON_PART_DAYS:", "        if False:", "is filed under part"),
    ("a Disaster run's bosses averaged in", "chaos_estimate:is_measured",
     "is_current(run) and hard_level(run) is None", "is_current(run)",
     "Disaster pays more"),
]
