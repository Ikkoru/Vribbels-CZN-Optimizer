"""Event names and totals, and Excursion type counts, read off the game
client.

Four ways this goes wrong with nothing to show for it:

1. **A join picks up the wrong row, or none.** The wire names an event
   by its schedule id, which turns up in a different column of the
   client's event table for each kind of event, and some kinds are
   named in other tables altogether. A miss reads as the id, or as a
   floor where the total was known; a wrong row reads as a plausible
   name or total for another event. Held on a synthetic client here.
2. **The cache outlives a patch.** It is good only for the install and
   the build it was read at, and a stale one shows last patch's names
   with nothing to say so.
3. **The shipped table falls behind the client**, so a player whose
   client the program cannot read sees an older patch's names. Held to
   the installed client where its build is the one the table states.
4. **A long name pushes the Checklist off the window.** The Other
   column is as wide as its widest row and the grid cannot shrink it,
   so a name wider than the room left runs the last column off the
   right edge. The widest name the client holds is put among the live
   events and the tab measured at the default window size, at every UI
   scale offered, each in a process of its own: Tk caches a font given
   as a tuple per display, so a second root in one process measures
   text at the first one's size. Fonts round differently at each scale,
   so the widest name and the room left are not the same at any two.

Skips the window half where Tk cannot open a display or no capture is
on hand, and the client half where no client is installed.
"""

import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from ._harness import (add_source_to_path, newest_snapshot, note,
                       REPO_ROOT, SOURCE_ROOT)
import itertools

NAME = "event names, event totals and Excursion counts follow the game client"

# What the injected event is filed under. Any Checklist group would do:
# the label is what is measured, not the reading beside it.
WIDEST_GROUP = "EVENT_SCHEDULE"
# A schedule no client names, given a name longer than any room.
LONGEST_KEY = "event_schedule_probe_longest_1"


class _FakeClient:
    """Just enough of `game_client.Client` for its readers."""

    def __init__(self, tables, texts):
        self.tables = tables
        self.texts = texts
        # The archive's file list, as the readers walking every table of
        # a kind see it: each table as `db/<name>.db`.
        self.archive = type("Archive", (), {"files": [
            "db/%s.db" % name for name in tables]})()

    def rows(self, name):
        return self.tables.get(name, [])

    def text(self):
        return self.texts


def _event(row_id, title, deleted="NO", **links):
    row = {"id": row_id, "title": title, "delete_flag": deleted,
           "link_event_schedule_id": "none", "multiple_link": "none",
           "multiple_key": "none"}
    row.update(links)
    return row


def _joins(gc):
    """The readers on a synthetic client. Returns complaints."""
    out = []
    texts = {
        "t_director": "Memoirs of the <color_red>Chief</>",
        "t_old": "An Old Name", "t_new": "The New Name",
        "t_trial": "Virtual Tactical Simulation",
        "t_trauma": "Successor's Guiding Light",
        "t_return": "Visit the Festival", "t_carnival": "Nightmare Carnival",
        "t_wide": "Wide" + chr(0x1F600) + " name",
        "t_page": "Nightmare Carnival", "t_attend": "Attendance Check",
        "t_exchange": "Exchange", "t_parade": "Parade",
        gc.COMBATANT_NAME % "30117": "Olga",
        gc.COMBATANT_NAME % "1052": "Narja",
        gc.COMBATANT_NAME % "1040": "Beryl",
    }
    tables = {
        gc.EVENT_TABLE: [
            _event("event_153", "t_director",
                   link_event_schedule_id="event_schedule_director_002"),
            _event("event_1", "t_old", deleted="YES",
                   multiple_link="event_shared_01"),
            _event("event_2", "t_new", multiple_link="event_shared_01"),
            _event("event_134", "t_trial",
                   multiple_key="event_combatant_trial_14"),
            _event("event_98", "t_trauma", multiple_link="evn_trc_30048_1"),
            _event("event_9", "t_wide", multiple_key="event_wide"),
            _event("event_10", "t_missing", multiple_key="event_untexted"),
        ],
        gc.TRAUMA_CODE_TABLE: [
            {"id": "evn_trc_30048_1",
             "link_trauma_code_schedule_id": "schedule_trc_30048"}],
        gc.EVENT_NAME_TABLES[0][0]: [
            {"multiple_link": "event_return_daily_check_02",
             "title": "t_return"}],
        gc.EVENT_NAME_TABLES[1][0]: [
            {"id": "countdown_attendance_1st", "content_desc": "t_carnival"}],
        gc.TRIAL_TABLE: [
            {"id": "event_combatant_trial_14",
             gc.TRIAL_LEAD: "combatant_trial_1052_1"},
            {"id": "event_combatant_trial_17",
             gc.TRIAL_LEAD: "combatant_trial_30117"},
            # Numbered twice, as the 10-21 patch's are: no table names a
            # `_18_` kin, so the name comes from the trials a number up.
            {"id": "event_combatant_trial_18_1",
             gc.TRIAL_LEAD: "combatant_trial_1040"}],
        # The Nightmare Carnival: a whole named by its page, and the
        # events inside it by the whole and their own titles. A part
        # with no schedule names nothing, and a part of no define is
        # nobody's.
        gc.SPECIAL_DEFINE_TABLE: [
            {"id": "sp_event_1", "link_special_event_content_key": "sp_event_1",
             "link_event_schedule_id": "event_schedule_1st_year_1"}],
        gc.SPECIAL_CONTENT_TABLE: [
            {"id": "sp_event_1_1", "link_top_menu_id": "page_carnival",
             "title": "t_attend", "multiple_link": "event_daily_1st_anni",
             "link_event_schedule_id": "none"},
            {"id": "sp_event_1_2", "link_top_menu_id": "page_carnival",
             "title": "t_exchange", "multiple_link": "payment_event_01",
             "link_event_schedule_id": "none"},
            {"id": "sp_event_1_3", "link_top_menu_id": "page_carnival",
             "title": "t_parade", "multiple_link": "none",
             "link_event_schedule_id": "none"},
            {"id": "sp_event_10_1", "link_top_menu_id": "page_carnival",
             "title": "t_attend", "multiple_link": "event_of_no_define",
             "link_event_schedule_id": "none"}],
        gc.TOP_MENU_TABLE: [{"id": "page_carnival", "scene_name": "t_page"}],
        gc.VISIT_TABLE: (
            [{"group": "normal_visit_1003"}] * 7
            + [{"group": "normal_visit_30117"}] * 11
            + [{"group": "normal_visit_20001"}]),
    }
    client = _FakeClient(tables, texts)
    names = gc.event_names(client)
    want = {
        "event_schedule_director_002": "Memoirs of the Chief",
        "event_153": "Memoirs of the Chief",
        "event_shared_01": "The New Name",
        "schedule_trc_30048": "Successor's Guiding Light",
        "event_return_daily_check_02": "Visit the Festival",
        "countdown_attendance_1st": "Nightmare Carnival",
        "event_combatant_trial_14": "Virtual Tactical Simulation - Narja",
        "event_combatant_trial_17": "Virtual Tactical Simulation - Olga",
        "event_combatant_trial_18_1": "Virtual Tactical Simulation - Beryl",
        "event_wide": "Wide name",
        "event_schedule_1st_year_1": "Nightmare Carnival",
        "event_daily_1st_anni": "Nightmare Carnival - Attendance Check",
        "payment_event_01": "Nightmare Carnival - Exchange",
    }
    for key, name in want.items():
        if names.get(key) != name:
            out.append(
                f"the client reader names {key!r} {names.get(key)!r}, not "
                f"{name!r}. Each kind of event reaches its name its own "
                f"way (`game_client.event_names`), and a miss reads as the "
                f"bare id on the Checklist.")
    for key in ("event_untexted", "none", "event_of_no_define"):
        if key in names:
            out.append(
                f"the client reader named {key!r} ({names[key]!r}). A row "
                f"with no English text, the table's `none`, or a special "
                f"event's part no define owns, names nothing; named, it "
                f"reads as some other event's name.")
    visits = gc.excursion_types(client)
    if visits != {1003: 7, 30117: 11}:
        out.append(
            f"Excursion types read {visits}, not {{1003: 7, 30117: 11}}. A "
            f"partner's single placeholder row has to be left out, or a "
            f"combatant whose list is not out yet reads 'n/1'.")
    items = gc.item_names(_FakeClient({}, {
        "item@name@4020001": "<color_red>Event Coin</>",
        "item@name@4020002": "",
        "item@name@x1": "Not an item",
        "item@desc@4020001": "Not a name"}))
    if items != {4020001: "Event Coin"}:
        out.append(
            f"item names read {items}, not {{4020001: 'Event Coin'}}. Only "
            f"`item@name@<res_id>` with text names an item, markup taken "
            f"out; anything else lands a description or a blank where the "
            f"Capture Log shows an item.")
    # **The game names an item by its row's `name` column**, which can
    # point at another id's text: every season's Memory of Light holds
    # 3000006's, and the text under its own id is one no screen shows.
    items = gc.item_names(_FakeClient({
        "item_material@item": [
            {"id": "3000010", "name": "item@name@3000006"},
            {"id": "3000011", "name": "item@name@3000011"},
            {"id": "3000012", "name": "item@name@missing"}]}, {
        "item@name@3000006": "Memory of Light",
        "item@name@3000010": "Tactical Manual Processor",
        "item@name@3000011": "Own Name",
        "item@name@3000012": "Its Own Id's",
        "item@name@3000099": "No Row"}))
    for rid, want, why in (
            (3000010, "Memory of Light", "its row's name column names it"),
            (3000011, "Own Name", "a row naming its own id's text"),
            (3000012, "Its Own Id's", "a row whose key has no text falls "
                                      "back on its own id's"),
            (3000099, "No Row", "an id no row holds keeps its own id's "
                                "text")):
        if items.get(rid) != want:
            out.append(f"item {rid} reads {items.get(rid)!r}, not {want!r}: "
                       f"{why} (`game_client.item_names`).")
    return out


def _totals(gc):
    """What each event holds, on a synthetic client. Returns complaints."""
    def missions(event, count, prefix):
        return [{"id": "%s_%02d" % (prefix, n), "link_event_id": event}
                for n in range(1, count + 1)]

    client = _FakeClient({
        gc.EVENT_TABLE: [
            _event("event_153", "t",
                   link_event_schedule_id="event_schedule_director_002"),
            _event("event_146", "t", multiple_link="event_bartender_01"),
            _event("event_160", "t",
                   link_event_schedule_id="event_schedule_love_4"),
            # A retired row under the same schedule as a live one.
            _event("event_1", "t", deleted="YES",
                   multiple_link="event_shared_01"),
            _event("event_2", "t", multiple_link="event_shared_01"),
            _event("event_77", "t", multiple_key="event_no_missions"),
        ],
        gc.MISSION_TABLE: (
            missions("event_153", 21, "dir")
            + missions("event_146", 24, "bar")
            + missions("event_160", 1, "love")
            + missions("event_1", 5, "old")
            + missions("event_2", 9, "new")),
        gc.STEP_TABLE: [{"link_event_mission_id": "love_01"}] * 21,
        gc.DEFINE_TABLE: [
            {"link_event_id": "event_146",
             "special_reward_link_item_id": "3000001"},
            {"link_event_id": "event_153",
             "special_reward_link_item_id": "-1"}],
        gc.CHECK_IN_DEFINES: [
            {"id": "event_daily_16", "key": "daily_check_16"},
            {"id": "event_daily_99", "key": "daily_check_99"}],
        gc.CHECK_IN_DAYS: [{"id": "daily_check_16_%d" % n}
                           for n in range(1, 15)],
        # A countdown's days, a payment event's tiers and a Trauma
        # Code's rewards, each numbered under its define's key: a row
        # of another key, or not numbered, is none of them.
        gc.COUNTDOWN_DEFINES: [
            {"id": "countdown_attendance_1st",
             "link_countdown_attendance_day_key": "countdown_1st"}],
        gc.COUNTDOWN_DAYS: [{"id": "countdown_1st_%02d" % n}
                            for n in range(1, 16)]
        + [{"id": "countdown_1st_dday"}, {"id": "countdown_10th_01"}],
        gc.PAYMENT_DEFINES: [
            {"id": "payment_define_01", "link_item_id": "3930006",
             "link_event_schedule_id": "payment_event_01",
             "link_event_payment_reward_key": "payment_reward_01"}],
        gc.PAYMENT_TIERS: [
            {"id": "payment_reward_01_%02d" % n, "point": str(points)}
            for n, points in ((2, 1000), (1, 300), (3, 2000))]
        + [{"id": "payment_reward_01_x", "point": "5"}],
        gc.TRAUMA_CODE_TABLE: [
            {"id": "evn_trc_30134_1",
             "link_trauma_code_schedule_id": "schedule_trc_30134",
             "link_trauma_code_achievement_key": "trauma_code_06",
             "style_link_item_id": "9300337"}],
        gc.TRAUMA_ACHIEVEMENTS: [{"id": "trauma_code_06_%02d" % n}
                                 for n in range(1, 7)]
        + [{"id": "trauma_code_05_01"}],
        gc.TRIAL_TABLE: [
            {"id": "event_combatant_trial_18_1",
             "slot_1_link_event_combatant_trial_slot_id":
                 "combatant_trial_1040",
             "slot_2_link_event_combatant_trial_slot_id":
                 "combatant_trial_1056",
             "slot_3_link_event_combatant_trial_slot_id": "none",
             "slot_1_link_gacha_list_id": "gacha_pickup_combatant_30134"}],
    }, {})
    tasks = gc.daily_tasks(_FakeClient({gc.DAILY_TASK_TABLE: [
        {"id": "daily_achieve_001", "count": "1", "point_count": "20"},
        {"id": "daily_achieve_005", "count": "120", "point_count": "40"},
        {"id": "daily_achieve_bad", "count": "x", "point_count": "20"},
        {"id": "daily_achieve_none", "count": "1", "point_count": "0"}]},
        {}))
    if tasks != {"daily_achieve_001": [1, 20], "daily_achieve_005": [120, 40]}:
        return [
            f"the client's daily tasks read {tasks}. Each is its count and "
            f"the Activity it pays, both whole numbers above nothing; a row "
            f"that is not stands for no task."]
    got = gc.event_totals(client)
    want = {"event_schedule_director_002": [21, 0, 0],
            "event_bartender_01": [24, 1, 0],
            "event_schedule_love_4": [21, 0, 1],
            "event_shared_01": [9, 0, 0],
            "event_daily_16": [14, 0, 0],
            "countdown_attendance_1st": [15, 0, 0],
            "payment_event_01": [3, 0, 0],
            "schedule_trc_30134": [6, 1, 0]}
    if got != want:
        return [
            f"the client's event totals read {got}, not {want}. Missions "
            f"count by their event, a step track by the steps on its one "
            f"mission, a define row's special reward is a final reward "
            f"unless it names none, a check-in or a countdown counts its "
            f"days, a payment event its tiers, a Trauma Code its rewards "
            f"and its sticker as the final one, a live row beats a "
            f"retired one under the same schedule, and an event with "
            f"nothing to count is left out."]
    out = []
    goals = gc.event_goals(_FakeClient({
        gc.EVENT_TABLE: [_event("event_%d" % n, "t",
                                link_event_schedule_id="event_goal_%d" % n)
                         for n in range(1, 6)],
        gc.MISSION_TABLE: [
            {"id": "one", "link_event_id": "event_1", "count": "12"},
            {"id": "ladder", "link_event_id": "event_2", "count": "2100"},
            {"id": "two_1", "link_event_id": "event_3", "count": "5"},
            {"id": "two_2", "link_event_id": "event_3", "count": "5"},
            {"id": "once", "link_event_id": "event_4", "count": "1"},
            {"id": "final", "link_event_id": "event_5", "count": "9"}],
        gc.STEP_TABLE: [{"link_event_mission_id": "ladder"}] * 21,
        gc.DEFINE_TABLE: [{"id": "d", "link_event_id": "event_5",
                           "special_reward_link_item_id": "3000001"}]}, {}))
    if goals != {"event_goal_1": 12}:
        out.append(
            f"the events of one mission read {goals}, not the one of "
            f"twelve. A step track's count is its ladder's, several "
            f"missions are counted by their rewards, a count of 1 says "
            f"nothing more than the reward, and a final reward is one more "
            f"than the mission (`event_goals`).")
    events = gc.payment_events(client)
    tiers = [["payment_reward_01_01", 300], ["payment_reward_01_02", 1000],
             ["payment_reward_01_03", 2000]]
    if events != {"payment_event_01": {"define": "payment_define_01",
                                       "item": 3930006, "tiers": tiers}}:
        out.append(
            f"the payment events read {events}. Each is filed by its "
            f"schedule, names its define -- the wire files the claims "
            f"under that -- and its token, and lists its tiers in their "
            f"own order with the tokens each takes.")
    slots = gc.trial_slots(client)
    if slots != {"event_combatant_trial_18_1": ["combatant_trial_1040",
                                                "combatant_trial_1056"]}:
        out.append(
            f"the trials' slots read {slots}. A trial is every slot "
            f"column naming one, in order; `none` is no slot, and a "
            f"slot's banner column is not a slot.")
    return out


def _feature_events(gc):
    """An event run inside another's screen: named by its feature's
    page, holding its own mission define's missions, which the host's
    count gives up. Returns complaints."""
    out = []
    host = [{"id": "event_park_01_01_%02d" % n, "link_event_id": "event_9"}
            for n in range(1, 4)]
    guest = [{"id": "event_order_01_%02d_%02d" % (page, n),
              "link_event_id": "event_9"}
             for page, count in ((1, 8), (2, 9)) for n in range(1, count + 1)]
    client = _FakeClient({
        gc.EVENT_TABLE: [_event("event_9", "title_park",
                                link_event_schedule_id="event_park_01")],
        gc.MISSION_TABLE: host + guest,
        gc.DEFINE_TABLE: [
            {"id": "event_park_01", "link_event_id": "event_9",
             "link_event_mission_set_key": "event_park_01",
             "special_reward_link_item_id": "3000001"},
            {"id": "event_order_01", "link_event_id": "none",
             "link_event_mission_set_key": "event_order_01",
             "special_reward_link_item_id": "-1"}],
        "event_order@order_manage_define": [
            {"id": "order_manage_define_01",
             "link_event_mission_define_id": "event_order_01",
             "link_event_schedule_id": "event_order_01"}],
        # A define naming no schedule claims nothing.
        "event_park@park_define": [
            {"id": "park_01", "link_event_mission_define_id": "event_park_01",
             "link_event_schedule_id": "none"}],
        gc.TOP_MENU_TABLE: [
            {"id": "a_order_manage_main", "scene_name": "menu_order"},
            {"id": "a_order_manage_stage", "scene_name": "menu_stage"}],
    }, {"title_park": "Dream Park", "menu_order": "Rules of Order",
        "menu_stage": "Stages"})
    names = gc.event_names(client)
    if names.get("event_order_01") != "Rules of Order":
        out.append(
            f"an event run inside another's screen is named "
            f"{names.get('event_order_01')!r}, not 'Rules of Order': it has "
            f"no `event@event` row, and its feature's define row and the "
            f"feature's `_main` top-menu page name it (`feature_events`).")
    totals = gc.event_totals(client)
    for key, want in (("event_order_01", [17, 0, 0]),
                      ("event_park_01", [3, 1, 0])):
        if totals.get(key) != want:
            out.append(
                f"{key} holds {totals.get(key)!r}, not {want!r}: missions "
                f"filed under the host's event id but under another "
                f"define's set key are that define's event's, and the "
                f"host's count gives them up (`event_totals`).")
    return out


def _story_stars(gc):
    """A story chapter's stars: its battles' conditions, only under a
    ladder, and the day it opens. Returns complaints."""
    def chapter(number, ladder):
        return {"id": "disaster_s05_%02d" % number, "type": "disaster",
                "number": str(number), "name": "name_%d" % number,
                "link_story_map_node_key": "node_%d" % number,
                gc.STAR_LADDER: ladder}

    def mission(battle, stem):
        return dict({column: "%s_%d" % (stem, n)
                     for n, column in enumerate(gc.STAR_CONDITIONS, start=1)},
                    id=battle)

    got = gc.story_stars(_FakeClient({
        gc.STORY_CHAPTER_TABLE: [chapter(0, "none"),
                                 chapter(1, "disaster_s05_01"),
                                 chapter(2, "none")],
        # A story node between the battles has no conditions.
        gc.STORY_NODE_TABLE: [{"id": "node_1_18"}, {"id": "node_1_19"},
                              {"id": "node_2_19"}],
        # The chapter after the patch's edge borrows the conditions.
        gc.STAR_MISSIONS: [mission("node_1_19", "sim_01"),
                           mission("node_2_19", "sim_01"),
                           mission("event_node_2_03", "ev")],
        gc.STAR_REWARDS: [
            {"id": "disaster_s05_01_01", "total_star_count": "1"},
            {"id": "disaster_s05_01_02", "total_star_count": "3"}],
        gc.DISASTER_CONSTANTS: [{"id": "open_main", "value": "21"},
                                {"id": "open_story_3", "value": "42"}],
        gc.CONDITION_SCHEDULES: [
            {"id": "event_disaster_005_chapter_2",
             "condition_type": gc.CHAPTER_GATE,
             "opt_1_multiple_link": "[disaster_s05]", "opt_2": "[3]"}],
        # A Node List: one chapter with a ladder opening two days in,
        # one without.
        gc.NODELIST_TABLE: [{"id": "event_nodelist_008",
                             "node_0_day": "0",
                             "node_0_multiple_link": "event_chapter_30075_01",
                             "node_1_day": "2",
                             "node_1_multiple_link": "event_chapter_30075_02"}],
        gc.EVENT_CHAPTER_TABLE: [
            {"id": "event_chapter_30075_01", "number": "1", "name": "vac",
             "link_story_map_node_key": "event_node_1",
             gc.STAR_LADDER: "none"},
            {"id": "event_chapter_30075_02", "number": "2", "name": "neg",
             "link_story_map_node_key": "event_node_2",
             gc.STAR_LADDER: "disaster_s05_01"}],
        gc.EVENT_NODE_TABLE: [{"id": "event_node_2_03"}],
    }, {"name_1": "Resolution", "neg": "Negotiation"}))
    disaster = ("disaster_s05", "DISASTER_SEASON")
    want = {
        "disaster_s05_01": {
            "owner": disaster[0], "group": disaster[1], "number": 1,
            "name": "Resolution - Stars", "opens": 21,
            "stars": ["sim_01_1", "sim_01_2", "sim_01_3"], "total": 3},
        "disaster_s05_02": {
            "owner": disaster[0], "group": disaster[1], "number": 2,
            "name": "Chapter 2 - Stars", "opens": 42, "stars": [],
            "total": None},
        "event_chapter_30075_02": {
            "owner": "event_nodelist_008", "group": "EVENT_NODELIST_PAGE",
            "number": 2, "name": "Negotiation - Stars", "opens": 2,
            "stars": ["ev_1", "ev_2", "ev_3"], "total": 3}}
    if got != want:
        return [f"the story chapters' stars read {got}, not {want}. A "
                f"chapter's stars are its battles' conditions under a "
                f"ladder and none without one, its total the ladder's top, "
                f"and it opens by its gate, else with the season's content; "
                f"a Node List's chapter opens on its day in the list, and "
                f"one with no ladder is not listed."]
    return []


def _operation_events(gc):
    """A Joint Operation's event lists the achievements claimed once, in
    their order, and not the week's tiers. Returns complaints."""
    def reward(number, reset, key="core_s1"):
        return {"id": f"{key}_{number}", "reset_type": reset}

    got = gc.operation_events(_FakeClient({
        gc.MULTIPLAY_ACHIEVEMENTS: [
            reward(1, "RESET_WEEKLY"), reward(10, "RESET_NONE"),
            reward(9, "RESET_NONE"), reward(1, "RESET_NONE", "core_s10")],
        gc.MULTIPLAY_DEFINES: [
            {"id": "multiplay_core_s1",
             "multiplay_type": "MULTIPLAY_TYPE_CORE_BREAK",
             "link_multiplay_achievement_key": "core_s1"}],
        gc.EVENT_TABLE: [
            _event("event_1", "a", type="EVENT_CORE_BREAK",
                   link_event_schedule_id="event_core_break_1"),
            _event("event_2", "b", type="EVENT_ARENA",
                   link_event_schedule_id="event_arena_1")],
    }, {}))
    want = {"event_core_break_1": {"multiplay_core_s1": ["core_s1_9",
                                                         "core_s1_10"]}}
    if got != want:
        return [f"the Joint Operations' events read {got}, not {want}: an "
                f"event takes the operations of its type, each with the "
                f"achievements that never reset."]
    return []


def _shipped_kept(gc):
    """Every shipped event entry reaches its reader. An accessor drops
    an entry of the wrong shape without a word, and with it the row: a
    client patch moving a column fills the table with nothing."""
    from game_data import from_client
    out = []
    for table, known in (("STORY_STARS", gc.known_story_stars),
                         ("DISPATCHES", gc.known_dispatches),
                         ("PAYMENT_EVENTS", gc.known_payment_events),
                         ("EVENT_GOALS", gc.known_event_goals),
                         ("TRAUMA_CODES", gc.known_trauma_codes),
                         ("FREE_GACHAS", gc.known_free_gachas),
                         ("LOGIN_REWARDS", gc.known_login_rewards),
                         ("OPERATION_EVENTS", gc.known_operation_events)):
        held = getattr(from_client, table)
        lost = sorted(set(held) - set(known()))
        if lost or not held:
            out.append(f"from_client.{table} ships {len(held)} entries and "
                       f"its accessor drops {lost}: their rows never show. "
                       f"Has the client moved a column "
                       f"`game_client.{table.lower()}` reads?")
    chapters = from_client.STORY_STARS
    newest = max((entry["owner"] for entry in chapters.values()
                  if entry["group"] == gc.DISASTER_GROUP), default=None)
    short = {key: len(entry["stars"]) for key, entry in chapters.items()
             if entry["owner"] == newest and entry["total"]
             and len(entry["stars"]) != entry["total"]}
    if short:
        out.append(f"the newest season's chapters ship {short} star "
                   f"conditions, not the stars their last reward takes: the "
                   f"row counts no star earned until its reward is claimed.")
    return out


def _accessors(gc):
    """The client's facts over the shipped table, the shipped table over
    nothing. Returns complaints."""
    from game_data import from_client
    out = []
    shipped_key, shipped_name = next(iter(from_client.EVENT_NAMES.items()))
    try:
        gc.use({"event_names": {shipped_key: "From This Client",
                                "event_new_one_9": "Brand New"},
                "excursion_types": {"1003": 12}})
        if gc.event_name(shipped_key) != "From This Client":
            out.append(
                f"{shipped_key!r} reads {gc.event_name(shipped_key)!r} "
                f"where this machine's client says 'From This Client'. "
                f"The installed client is the newer source and has to win "
                f"over the shipped table.")
        if gc.event_name("event_new_one_12") != "Brand New":
            out.append(
                "a numbered schedule no table names did not take the name "
                "every other member of its kind shares "
                "(`game_client.family_name`).")
        if gc.visit_types(1003) != 12:
            out.append(
                f"combatant 1003 reads {gc.visit_types(1003)} Excursion "
                f"types where this machine's client says 12.")
        gc.use(None)
        if gc.event_name(shipped_key) != shipped_name:
            out.append(
                f"with no client read, {shipped_key!r} reads "
                f"{gc.event_name(shipped_key)!r}, not the shipped "
                f"{shipped_name!r}.")
        if gc.event_name("event_nobody_named_this") is not None:
            out.append("an id nothing names came back named, where the "
                       "Checklist needs None to fall back to the id.")
        out.extend(_totals_precedence(gc))
        out.extend(_item_precedence(gc))
    finally:
        gc.use(None)
    return out


def _totals_precedence(gc):
    """Event totals: this machine's client over the shipped table, and
    nothing malformed from either. Returns complaints."""
    from game_data import from_client
    out = []
    shipped_key, shipped = next(iter(from_client.EVENT_TOTALS.items()))
    gc.use({"event_totals": {shipped_key: [99, 1, 0],
                             "event_new_one_9": [5, 0, 0],
                             "event_short": [1, 2],
                             "event_negative": [-1, 0, 0]}})
    known = gc.known_event_totals()
    for key, want, why in (
            (shipped_key, (99, 1, 0),
             "this machine's client is newer than the shipped table"),
            ("event_new_one_9", (5, 0, 0),
             "an event only the client holds has to be held"),
            ("event_short", None, "a total is three figures"),
            ("event_negative", None, "a count is never below nothing")):
        if known.get(key) != want:
            out.append(f"{key!r} reads {known.get(key)!r}, not {want!r}: "
                       f"{why}.")
    task_key, task = next(iter(from_client.DAILY_TASKS.items()))
    gc.use({"daily_tasks": {task_key: [99, 1], "daily_achieve_bad": [1]}})
    held = gc.known_daily_tasks()
    if held.get(task_key) != (99, 1) or "daily_achieve_bad" in held:
        out.append(
            f"the daily tasks read {held.get(task_key)!r} for {task_key!r} "
            f"where this machine's client says (99, 1), or kept a task "
            f"that is not two figures.")
    gc.use(None)
    if gc.known_daily_tasks().get(task_key) != tuple(task):
        out.append(f"with no client read, {task_key!r} is not the shipped "
                   f"{tuple(task)!r}: the Activities row would read '-'.")
    if gc.known_event_totals().get(shipped_key) != tuple(shipped):
        out.append(
            f"with no client read, {shipped_key!r} reads "
            f"{gc.known_event_totals().get(shipped_key)!r}, not the shipped "
            f"{tuple(shipped)!r}: a player whose client cannot be read "
            f"gets floors where the build knew the totals.")
    return out


def _item_precedence(gc):
    """Item names: this machine's client over the shipped table, and
    both over the program's tables, which name only what neither does;
    a placeholder is no name. Returns complaints."""
    from game_data import constants, from_client
    from game_data.constants import NAMED_MATERIALS, item_names
    out = []
    own_id, _row = next(iter(NAMED_MATERIALS.items()))
    shipped_id = next(rid for rid in from_client.ITEM_NAMES
                      if rid not in NAMED_MATERIALS
                      and rid not in constants.RECORDED_NAMES)
    try:
        constants.RECORDED_NAMES[999999904] = "Named By Hand"
        constants.RECORDED_NAMES[999999905] = "Only The Program's"
        gc.use({"item_names": {"999999901": "Client Only Item",
                               str(shipped_id): "Client Over Shipped",
                               str(own_id): "The Client's",
                               "999999904": "???"}})
        names = item_names()
    finally:
        constants.RECORDED_NAMES.pop(999999904, None)
        constants.RECORDED_NAMES.pop(999999905, None)
    for rid, want, why in (
            (999999901, "Client Only Item",
             "an item only the client names has to be named, or the "
             "Capture Log shows its id"),
            (shipped_id, "Client Over Shipped",
             "this machine's client is newer than the shipped table"),
            (own_id, "The Client's",
             "the client's names go over the program's tables, which "
             "would otherwise go on naming an id a patch gave to another "
             "item; `--audit` lists where they disagree"),
            (999999904, "Named By Hand",
             "a placeholder is no name, and the program's stands"),
            (999999905, "Only The Program's",
             "the program's tables name what no client read holds")):
        if names.get(rid) != want:
            out.append(f"item {rid} is named {names.get(rid)!r}, not "
                       f"{want!r}: {why}.")
    gc.use(None)
    if item_names().get(shipped_id) != from_client.ITEM_NAMES[shipped_id]:
        out.append(
            f"with no client read, item {shipped_id} is named "
            f"{item_names().get(shipped_id)!r}, not the shipped "
            f"{from_client.ITEM_NAMES[shipped_id]!r}: a player whose client "
            f"cannot be read sees its id in the Capture Log.")
    return out


def _late_read(gc):
    """The Checklist's item names follow a client read that lands after
    they were first asked for, as the first launch after a patch has
    it: the read runs on a worker and the tab is built before it ends.
    Returns complaints."""
    from views import checklist
    try:
        gc.use(None)
        checklist.item_name(0)
        gc.use({"item_names": {"999999903": "Landed Late"}})
        named = checklist.item_name(999999903)
    finally:
        gc.use(None)
    if named != "Landed Late":
        return [
            f"an item a client read named after the Checklist first asked "
            f"for a name reads {named!r} there, not 'Landed Late'. On the "
            f"first launch after a patch the read lands late, and every "
            f"item the patch added -- the new season's shop -- shows its "
            f"id until the next launch (`views.checklist.item_name`)."]
    return []


def _manifest(folder, build, version=None):
    """A manifest header alone, which is all `build_of` reads."""
    import game_client as gc
    path = folder / gc.GAMERES / "manifest.ssra"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack(
        gc.SSRA_HEADER, b"SSRA", version or gc.SSRA_VERSION, build,
        0, 0, 0, 0, 0, 0, 0, 0))


def _cache(gc):
    """The cache answers only for the install and build it was read at.
    Returns complaints."""
    out = []
    work = Path(tempfile.mkdtemp())
    try:
        install, other = work / "game", work / "elsewhere"
        _manifest(install, 88)
        _manifest(other, 88)
        settings = work / "settings"
        settings.mkdir()
        facts = {"format": gc.CACHE_FORMAT, "install": str(install),
                 "build": 88, "event_names": {"a": "A"},
                 "excursion_types": {}}
        (settings / gc.CACHE_FILE).write_text(json.dumps(facts),
                                              encoding="utf-8")
        if gc.cached(settings, install) != facts:
            out.append("a cache read off this install at its current build "
                       "was not used, so every launch reads the client.")
        if gc.cached(settings, other) is not None:
            out.append("a cache read off another install was used.")
        _manifest(install, 89)
        if gc.cached(settings, install) is not None:
            out.append(
                "a cache read at build 88 was used for build 89. A patch "
                "has to outdate it, or the names stay last patch's.")
        _manifest(install, 88, version=gc.SSRA_VERSION + 1)
        if gc.build_of(install) is not None:
            out.append("a manifest of a version this was not written "
                       "against stated a build, where it should state "
                       "none and leave the shipped names standing.")
        _manifest(install, 88)
        (settings / gc.CACHE_FILE).write_text("{not json", encoding="utf-8")
        if gc.cached(settings, install) is not None:
            out.append("an unreadable cache was used.")
        if gc.fallback(settings) is not None:
            out.append("an unreadable cache was the fallback.")
        # A build that will not read: the last read of an earlier build
        # stands while it is newer than the shipped tables.
        from game_data import from_client
        newer = dict(facts, build=from_client.BUILD + 1)
        (settings / gc.CACHE_FILE).write_text(json.dumps(newer),
                                              encoding="utf-8")
        if gc.fallback(settings) != newer:
            out.append("the last read of a build newer than the shipped "
                       "tables was not the fallback: a patch that makes the "
                       "client unreadable would show the older shipped names "
                       "(`game_client.fallback`).")
        (settings / gc.CACHE_FILE).write_text(
            json.dumps(dict(newer, build=from_client.BUILD)), encoding="utf-8")
        if gc.fallback(settings) is not None:
            out.append("a cache no newer than the shipped tables was the "
                       "fallback over them.")
        (settings / gc.CACHE_FILE).write_text(
            json.dumps(dict(newer, format=gc.CACHE_FORMAT + 1)),
            encoding="utf-8")
        if gc.fallback(settings) is not None:
            out.append("a cache of another format was the fallback: its "
                       "facts are shaped for another version of the program.")
        if gc.find_install(str(install)) != install:
            out.append("a folder the user named, holding a manifest, was "
                       "not the install found.")
        if gc.find_install(str(work / "nothing")) == work / "nothing":
            out.append("a named folder with no manifest was taken as the "
                       "install.")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def _shipped(gc):
    """The shipped table: drawable, and current with the installed
    client where both state the same build. Returns complaints."""
    from game_data import from_client
    out = []
    path = SOURCE_ROOT / "game_data" / "from_client.py"
    text = path.read_text(encoding="utf-8")
    if any(ord(ch) > 127 for ch in text):
        out.append(f"{path.name} holds a character past ASCII. "
                   f"`docs/client_tables.py --ship` writes escapes.")
    for key, name in from_client.EVENT_NAMES.items():
        if gc.clean(name) != name:
            out.append(f"{path.name} names {key!r} {name!r}, which "
                       f"`game_client.clean` would change: markup, or a "
                       f"character Tk stalls on.")
            break
    install = gc.find_install()
    if install is None:
        note("no game client installed, so the shipped names were not "
             "held to one")
        return out
    build = gc.build_of(install)
    if build != from_client.BUILD:
        note(f"the shipped names are from build {from_client.BUILD} and "
             f"the installed client is build {build}: "
             f"`python docs/client_tables.py --ship` brings them level")
        return out
    spec = importlib.util.spec_from_file_location(
        "client_tables", REPO_ROOT / "docs" / "client_tables.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    if tool.shipped_source(gc.Client(install)) != text:
        out.append(
            f"{path.name} says build {build}, and the installed client of "
            f"that build reads differently. Rerun `python "
            f"docs/client_tables.py --ship` and review the diff; a hand "
            f"edit there is overwritten by the next one.")
    return out


def _build_checklist(scale_name, work, snap):
    """The Checklist at `scale_name` over `snap`, mapped at alpha 0."""
    import tkinter as tk
    from tkinter import ttk

    from ui import scaling
    scaling.set_scale(scale_name)

    import czn_optimizer_gui as gui
    import ui.tabs as tabs_pkg
    from ui.context import AppContext
    from optimizer.optimizer import GearOptimizer
    from config import AppConfig
    import settings_manager
    import preset_manager
    import character_preset_manager
    import optimizer_settings_manager
    import log_presets_manager
    import checklist_manager

    root = tk.Tk()
    root.attributes("-alpha", 0.0)
    scaling.apply_font_scaling(root)
    style = ttk.Style()
    style.theme_use("clam")
    gui.OptimizerGUI.configure_styles(SimpleNamespace(
        style=style, colors=dict(gui.COLORS)))

    def load(cls):
        manager = cls(work)
        manager.load()
        return manager

    optimizer = GearOptimizer()
    optimizer.load_data(snap)
    sm = load(settings_manager.SettingsManager)
    notebook = ttk.Notebook(root)
    context = AppContext(
        root=root, notebook=notebook, optimizer=optimizer,
        capture_manager=None, config=AppConfig(sm), colors=dict(gui.COLORS),
        style=style, load_data_callback=None, refresh_callback=None,
        inventory_tab=None, heroes_tab=None, scoring_tab=None,
        optimizer_tab=None, recompute_upgrade_line_callback=None,
        settings_manager=sm,
        preset_manager=load(preset_manager.PresetManager),
        character_preset_manager=load(
            character_preset_manager.CharacterPresetManager),
        optimizer_settings_manager=load(
            optimizer_settings_manager.OptimizerSettingsManager),
        log_presets_manager=load(log_presets_manager.LogPresetsManager),
        checklist_manager=load(checklist_manager.ChecklistManager),
    )
    tab = tabs_pkg.ChecklistTab(notebook, context)
    notebook.add(tab.get_frame(), text="Checklist")
    notebook.pack(fill=tk.BOTH, expand=True)
    root.geometry("%dx%d" % (scaling.px(scaling.WINDOW_W),
                             scaling.px(scaling.WINDOW_H)))
    root.deiconify()
    return root, tab, optimizer


def _widest_name():
    """(schedule id, name) of the widest name the shipped table holds,
    in the Checklist's row font. Needs a Tk root."""
    import tkinter.font as tkfont
    from game_data import from_client
    from ui.tabs.checklist_tab import ROW_FONT
    font = tkfont.Font(font=ROW_FONT)
    return max(from_client.EVENT_NAMES.items(),
               key=lambda item: (font.measure(item[1]), item[0]))


def _measure(scale_name):
    """Every complaint about the widest name at one UI scale. Run in a
    process of its own."""
    add_source_to_path()
    from ui.tabs import checklist_tab as mod
    from ui.utils.presettle import _drain

    failures = []
    work = Path(tempfile.mkdtemp())
    live = SOURCE_ROOT / "settings"
    if live.exists():
        # A COPY: a refresh records the floor clock into checklist.json.
        shutil.copytree(live, work / "settings")
    try:
        root, tab, optimizer = _build_checklist(
            scale_name, work, newest_snapshot())
        try:
            key, name = _widest_name()
            now = time.time()
            groups = optimizer.raw_data.setdefault("event_schedules", {})
            groups.setdefault(WIDEST_GROUP, {})[key] = {
                "start_time": int(now - 3600),
                "end_time": int(now + 3 * 86400)}
            _drain(root, time.monotonic() + 30)
            tab.refresh_checklist()
            _drain(root, time.monotonic() + 30)
            failures.extend(_fits(root, tab, mod, key, name, scale_name))
            # **And a name longer than the tab can give room to**: cut,
            # with the spare width taken up to the floor between columns
            # -- the names take the room the tab has, not a fixed one.
            import game_client as gc
            longest = " - ".join([name] * 3)
            gc.use({"event_names": {LONGEST_KEY: longest}})
            groups[WIDEST_GROUP][LONGEST_KEY] = dict(
                groups[WIDEST_GROUP][key])
            tab.refresh_checklist()
            _drain(root, time.monotonic() + 30)
            failures.extend(_fits(root, tab, mod, LONGEST_KEY, longest,
                                  scale_name))
            failures.extend(_fills(root, tab, mod, scale_name))
        finally:
            root.destroy()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return failures


def _fits(root, tab, mod, key, name, scale):
    """The row naming `name` is drawn whole, and the tab still fits
    the default window. Returns complaints."""
    from views import checklist as view
    out = []
    row_key = view.EVENT_KEY_PREFIX + key
    holder = None
    for title, (text, rows) in tab.column_texts.items():
        for each, label, _widest in rows:
            if each == row_key:
                holder = (title, text, label)
    if holder is None:
        return [f"At {scale} the injected event {key!r} drew no Checklist "
                f"row, so nothing about its width was measured."]
    title, text, label = holder
    if label != name:
        # Cut to fit: the whole name has to be one hover away.
        if tab._event_tips.get(row_key) != name:
            out.append(
                f"At {scale} the {key!r} row reads {label!r} and its "
                f"tooltip {tab._event_tips.get(row_key)!r}: a name cut "
                f"to fit has to keep the whole of itself in the tip, or "
                f"the rest of it is nowhere on the tab.")
        if not label.startswith(name[:3]):
            return out + [
                f"At {scale} the {key!r} row reads {label!r}, which is "
                f"not {name!r} cut short: the label is not the client's "
                f"name, so the widest case was not the one measured."]
        try:
            marked = bool(int(text.tag_cget(
                view.EVENT_TIP_PREFIX + row_key, "underline") or 0))
        except (ValueError, Exception):              # noqa: BLE001
            marked = False
        if not marked:
            out.append(
                f"At {scale} the cut {label!r} is not underlined, so "
                f"nothing on screen says its whole name is a hover away.")
    at = text.search(label, "1.0", "end")
    if not at:
        return out + [f"At {scale} the {key!r} row's words {label!r} are "
                      f"not in the {title!r} column's text."]
    last = text.index(f"{at} lineend -1c")
    box = text.bbox(last)
    inside = text.winfo_width() - int(text.cget("borderwidth")) \
        - int(text.cget("padx"))
    if box is None or box[0] + box[2] > inside:
        out.append(
            f"At {scale} the {title!r} column's row for {name!r} runs "
            f"off its right end ({box} against {inside}px of Text). The "
            f"column is fitted to its widest label, so a row running off "
            f"it is that fitting gone wrong.")
    columns = sorted((frame for frame in tab._column_frames
                      if frame.winfo_ismapped()),
                     key=lambda w: w.winfo_rootx())
    if not columns:
        return out + [f"At {scale} no Checklist column mapped, so the fit "
                      f"was not measured."]
    edge = root.winfo_rootx() + root.winfo_width()
    over = columns[-1].winfo_rootx() + columns[-1].winfo_width() - edge
    if over > 0:
        out.append(
            f"At {scale}, with {name!r} among the live events, the "
            f"Checklist's last column runs {over}px past the right edge of "
            f"a default-sized window. The Other column is as wide as its "
            f"widest row and the grid cannot shrink it: a name is cut to "
            f"`ChecklistTab._name_room`, so that room is more than the tab "
            f"has to give.")
    for left, right in itertools.pairwise(columns):
        gap = right.winfo_rootx() - (left.winfo_rootx() + left.winfo_width())
        if gap < 0:
            out.append(f"At {scale}, with {name!r} live, two Checklist "
                       f"columns overlap by {-gap}px.")
    return out


def _fills(root, tab, mod, scale):
    """With a name too long for any room live, the columns sit at the
    floor apart but for what the cut itself leaves: the names took
    every pixel the tab had spare."""
    import tkinter.font as tkfont

    from views import checklist as view
    from ui.scaling import px
    columns = sorted((frame for frame in tab._column_frames
                      if frame.winfo_ismapped()),
                     key=lambda w: w.winfo_rootx())
    gaps = [right.winfo_rootx() - (left.winfo_rootx() + left.winfo_width())
            for left, right in itertools.pairwise(columns)]
    floor = px(mod.COLUMN_GAP_FLOOR)
    label = next((label for _t, (_text, rows) in tab.column_texts.items()
                  for key, label, _w in rows
                  if key == view.EVENT_KEY_PREFIX + LONGEST_KEY), "")
    # A cut falls on a character, and trims a separator before its mark,
    # so up to that much of the room goes unused -- shared out among
    # the spacers whole pixels at a time.
    unused = tab._fitted_room - tkfont.Font(font=mod.ROW_FONT).measure(label)
    extra = sum(gap - floor for gap in gaps)
    if not gaps or min(gaps) < floor - 1 or abs(extra - unused) > len(gaps):
        return [f"At {scale}, with a name longer than the tab can show "
                f"live, the Checklist's columns sit {gaps} apart, {extra}px "
                f"past the {floor}px floor in all, where the cut name "
                f"left {unused}px of its room unused. A cut name is given "
                f"what the tab has spare (`ChecklistTab._name_room`): "
                f"short of it the columns crowd, past it the name was cut "
                f"for room that was there."]
    return []


def run():
    add_source_to_path()
    import game_client as gc

    failures = []
    failures.extend(_joins(gc))
    failures.extend(_totals(gc))
    failures.extend(_feature_events(gc))
    failures.extend(_story_stars(gc))
    failures.extend(_operation_events(gc))
    failures.extend(_shipped_kept(gc))
    failures.extend(_accessors(gc))
    failures.extend(_late_read(gc))
    failures.extend(_cache(gc))
    failures.extend(_shipped(gc))

    try:
        import tkinter as tk
        probe = tk.Tk()
        probe.destroy()
    except Exception as exc:                # noqa: BLE001
        note(f"Tk cannot open a display here ({type(exc).__name__}), so "
             f"the widest name was not measured")
        return failures
    if newest_snapshot() is None:
        note("no snapshot in Vribbels/snapshots/, so the widest name was "
             "not measured on a Checklist")
        return failures
    from ui import scaling
    for scale_name in scaling.SCALE_CHOICES:
        done = subprocess.run(
            [sys.executable, "-m", __name__, scale_name], cwd=REPO_ROOT,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=300, check=False)
        lines = done.stdout.strip().splitlines()
        if done.returncode != 0 or not lines:
            failures.append(
                f"Measuring the Checklist at {scale_name} failed (exit "
                f"{done.returncode}): "
                f"{(done.stderr.strip() or done.stdout.strip())[-1200:]}")
            continue
        # The last line: whatever the app prints while it builds comes
        # before it.
        failures.extend(json.loads(lines[-1]))
    return failures


def _null_shipped_stars():
    from game_data import from_client
    for entry in from_client.STORY_STARS.values():
        entry["stars"] = [None] * len(entry["stars"] or [None])


def _drop_shipped_stars():
    from game_data import from_client
    for entry in from_client.STORY_STARS.values():
        entry["stars"] = []


# What this check must catch, for `checks/faults.py`.
FAULTS = [
    ("a feature's event left unnamed", "game_client:event_names",
     "for key, (family, _define) in feature_events(client).items():",
     "for key, (family, _define) in {}.items():",
     "run inside another's screen is named"),
    ("a step track read as one goal", "game_client:event_goals",
     'and rows[0].get("id") not in laddered', "", "events of one mission"),
    ("several missions read as one goal", "game_client:event_goals",
     "len(rows) == 1 and", "", "events of one mission"),
    ("a feature's missions left with the host", "game_client:_event_missions",
     "        if owner:\n", "        if False:\n", "the host's count gives"),
    ("an earlier build's read never the fallback", "game_client:fallback",
     "held = json.loads((Path(settings_dir) / CACHE_FILE).read_text(",
     "return None\n"
     "        held = json.loads((Path(settings_dir) / CACHE_FILE).read_text(",
     "was not the fallback"),
    ("special events not read", "game_client:event_names",
     "_special_events(client, texts).items()", "{}.items()",
     "names 'event_daily_1st_anni'"),
    ("a kind looked for one number off only", "game_client:family_name",
     "        if shared:\n", "        if True:\n",
     "names 'event_combatant_trial_18_1'"),
    ("a countdown's days not counted", "game_client:event_totals",
     'held = _numbered(countdown, row.get("link_countdown_attendance_day_key"))',
     "held = []", "countdown counts its"),
    ("a Trauma Code's sticker no final reward", "game_client:event_totals",
     'int(row.get("style_link_item_id") not in NO_LINK)', "0",
     "its sticker as the final one"),
    ("a trial's `none` taken for a slot", "game_client:trial_slots",
     "and row[column] not in NO_LINK", "", "`none` is no slot"),
    ("a placeholder chapter's stars counted", "game_client:story_stars",
     "if star not in NO_LINK + (None,)] if held else []",
     "if star not in NO_LINK + (None,)]", "the story chapters' stars read"),
    ("a battle with no conditions counted", "game_client:story_stars",
     "if star not in NO_LINK + (None,)] if held else []",
     "if star not in NO_LINK] if held else []",
     "the story chapters' stars read"),
    ("the week's tiers taken for an event's achievements",
     "game_client:operation_events",
     'if row.get("reset_type") == MULTIPLAY_KEPT]', "]",
     "the Joint Operations' events read"),
    ("a shipped chapter's conditions nulled", _null_shipped_stars, None,
     None, "STORY_STARS ships"),
    ("a shipped chapter's conditions lost", _drop_shipped_stars, None,
     None, "star conditions, not the stars"),
    ("a chapter's gate ignored", "game_client:_disaster_stars",
     "gates.get((season, number),", "{}.get((season, number),",
     "the story chapters' stars read"),
    ("a Node List chapter's day ignored", "game_client:story_stars",
     "_figure(define.get(\"node_%s_day\" % found.group(1))))", "0)",
     "the story chapters' stars read"),
    ("tiers in the table's order", "game_client:payment_events",
     "for tier in sorted(held, key=lambda t: int(",
     "for tier in sorted(held, key=lambda t: -int(",
     "in their own order"),
    ("the Checklist's item names built once", "views.checklist:item_name",
     "if built_at != game_client.generation():", "if built_at is None:",
     "not 'Landed Late'"),
    ("a client read not moving the generation", "game_client:use",
     "_generation += 1", "_generation += 0", "not 'Landed Late'"),
    ("the program's item names over the client's",
     "game_data.constants:item_names",
     "names.update(game_client.known_item_names())",
     "names = {**game_client.known_item_names(), **names}",
     "the client's names go over the program's tables"),
    ("a placeholder taken for a name", "game_client:known_item_names",
     "if str(res_id).isdigit() and isinstance(name, str) \\\n"
     "                and NAMING.search(name):",
     "if str(res_id).isdigit() and isinstance(name, str):",
     "a placeholder is no name"),
    ("an item named by its own id's text", "game_client:item_names",
     "                if isinstance(rid, int) and NAMING.search(name):\n"
     "                    out[rid] = name",
     "                if False:\n                    out[rid] = name",
     "its row's name column names it"),
    ("the program's tables not under the client's",
     "game_data.constants:item_names",
     "names = hand_item_names()", "names = {}",
     "name what no client read holds"),
]


if __name__ == "__main__":
    print(json.dumps(_measure(sys.argv[1])))
