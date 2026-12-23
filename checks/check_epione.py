"""The Epione tab reads each combatant's counseling right, end to end.

Five parts, each wrong without a sound:

* **The client reader** (`game_client.counseling`). An opener taken for
  a follow-up, a stability read off the story line where the choice
  table states another, or an older story table read in place of the
  newest, and every option, cure result and whiff count on the tab is
  someone else's. A scenario of a shape the reader does not know leaves
  its combatant with no counseling at all, so the shipped copy and the
  installed client are held to every scenario the client files.
* **The capture** (`Addon._note_counseling`). The login sends every
  combatant's records and who is broken down; after it, only a Chaos
  run's close and the counseling's own replies say what moved. One not
  folded in leaves the tab on the login's picks all session, a combatant
  counseled still red, or a breakdown never shown.
* **The model** (`epione.combatants`). Picked counts claimed or not; a
  reward waiting is one picked and not claimed; a record is played once
  listed. A count off by those reads a combatant done who is not.
* **The whiff count** (`epione.whiffs_to_come`, `epione.advice`). Held to
  a value iteration over every state, written apart from it: a wrong
  chance of a dead pair, or a wrong pick between two, sends the player
  the wrong way at every counseling.
* **The breakdown gauge** (`epione.stress_left`, `runs_left`,
  `average_gains`; `views.epione.list_rows`; the backfill
  `docs/chaos_runs_stress.py`). A run lost or left averaged in, an
  in-run Breakdown dropped, a rounding the wrong way, or the stress
  filed under a key the tab does not read, and the Stress left and
  Apx. runs columns say a breakdown is further off than it is.

* **A scenario of two openers** (`epione.only_pair`,
  `views.epione.card_lines`). Nothing is dealt there, so its cards are
  advised on without a click: held off, the tab waits for a mark that
  says nothing.

No Tk and no snapshot needed: the cases are synthetic, but for the
installed client's own scenarios, left out where there is none.
"""

import gzip
import importlib.util
import json
import tempfile
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from ._harness import add_source_to_path, note

NAME = "Epione counseling"

ID = "1003"
STORY = "counseling_1003_01"


# ----------------------------------------------------------- the reader

class _FakeClient:
    """Just enough of `game_client.Client` for `counseling`."""

    def __init__(self, tables, text):
        self.archive = type("A", (), {"files": {
            f"db/{name}.db": None for name in tables}})()
        self._tables, self._text = tables, text

    def rows(self, name):
        return self._tables[name]

    def text(self):
        return self._text


def _line(number, parent, side, opt, words, wire=True):
    return {"text_type": "SCORE_CHOICE_" + side, "choice": str(number),
            "use_choice": str(parent) if parent else "", "opt": str(opt),
            "text_en": words,
            "link_story_choice_id": f"{STORY}_{number}" if wire else ""}


# Openers 1-4, follow-ups 5-12 two an opener; every line naming its
# wire id but one, as the newer combatants' lines do not.
STORY_LINES = [
    {"text_type": "EMPTY"},
    {"text_type": "CAPTION", "text_en": "Nia is <b>drowning</b>."},
    {"text_type": "CAPTION", "text_en": "Not the opening line."},
    _line(1, 0, "L", 50, "Empathize<br>Sing Nia's song."),
    _line(2, 0, "L", 45, "Suggest<br>Ask for an autograph."),
    _line(3, 0, "R", 45, "Empathize<br>Play Nia's song.", wire=False),
    _line(4, 0, "R", 35, "Stimulate<br>Ask about the song."),
] + [_line(n, (n - 3) // 2, "L" if n % 2 else "R", 40, f"F{n}<br>Words {n}.")
     for n in range(5, 13)]

CLIENT_TABLES = {
    "counseling_archive@counseling_archive": [
        {"id": "1003_1", "link_story_id": STORY,
         "title": "counseling_archive_1003_title_1",
         "reward_link_item_id": "2000004", "reward_item_count": "50"},
        {"id": "1003_2", "link_story_id": "counseling_1003_02",
         "title": "counseling_archive_1003_title_2",
         "reward_link_item_id": "2000004", "reward_item_count": "50"}],
    "counseling_archive_set@counseling_archive_set": [
        {"link_char_base_id": ID, "link_counseling_archive_id":
         "[1003_1,1003_2]", "reward_link_item_id": "2000004",
         "reward_item_count": "150"}],
    "counseling_story_choice@counseling_story_choice": [
        {"id": f"{STORY}_{n}", "counseling_stability":
         "48" if n == 1 else STORY_LINES[n + 2]["opt"]}
        for n in range(1, 13)],
    "counseling_archive_contents@counseling_archive_contents": [
        {"id": f"1003_01_{n}", "reward_link_item_id": "2000004",
         "reward_item_count": "5"} for n in range(1, 13)],
    "story_content_counseling@story_component_counseling": [
        {"id": "story_compo_1003_start_1", "stability_min": "0",
         "stability_max": "0"},
        {"id": "story_compo_1003_end_1", "stability_min": "70",
         "stability_max": "79"},
        {"id": "story_compo_1003_end_3", "stability_min": "90",
         "stability_max": "110"}],
    "counseling_result@counseling_result": [
        {"id": "1003_1", "link_char_base_id": ID, "stability_point": "70",
         "reward_friendship": "5"},
        {"id": "1003_3", "link_char_base_id": ID, "stability_point": "90",
         "reward_friendship": "15"}],
    # The newest by its date is read; the second scenario's story has an
    # option under a follow-up there, a shape the whiff count does not
    # cover, and so is left out.
    "story_counseling_261021@story": [
        {"id": STORY, "info": json.dumps(STORY_LINES)},
        {"id": "counseling_1003_02", "info": json.dumps(
            STORY_LINES + [_line(13, 5, "L", 40, "Deeper<br>Words.")])}],
    "story_counseling_250101@story": [
        {"id": STORY, "info": json.dumps(STORY_LINES[:3])}],
}
CLIENT_TEXT = {"counseling_archive_1003_title_1": "Forget Me Not"}


def _reader_failures():
    import game_client
    out = []
    read = game_client.counseling(_FakeClient(CLIENT_TABLES, CLIENT_TEXT))
    held = read.get(int(ID))
    if held is None:
        return [f"the reader gave no counseling for {ID} ({read}): no "
                f"scenario of the right shape, as when the older dated story "
                f"table is read in place of the newest"]
    scenarios = held["scenarios"]
    if [s["id"] for s in scenarios] != ["1003_1"]:
        out.append(f"the reader kept scenarios {[s['id'] for s in scenarios]}, "
                   f"not 1003_1 alone: a story an option short, or the "
                   f"older dated story table read in place of the newest, "
                   f"puts a scenario of the wrong shape on the tab")
        return out
    first = scenarios[0]
    choices = {c[0]: c for c in first["choices"]}
    if choices.get(1, [None] * 6)[5] != 48:
        out.append(f"opener 1's stability read as {choices.get(1)}: the "
                   f"choice table's 48 goes over the story line's 50, and "
                   f"every cure result through it is off by the "
                   f"difference")
    if (choices.get(3) or [None] * 5)[3:5] != ["Empathize", "Play Nia's song."]:
        out.append(f"opener 3 reads {choices.get(3)}: its label and words "
                   f"are split at the <br>, and a line with no wire id of "
                   f"its own is still an option")
    if (choices.get(7) or [None] * 3)[1:3] != [2, "L"] \
            or (choices.get(4) or [None] * 3)[1:3] != [0, "R"]:
        out.append(f"options 7 and 4 read {choices.get(7)} and "
                   f"{choices.get(4)}: a follow-up names its opener, an "
                   f"opener none, each on its side")
    if first["line"] != "Nia is drowning.":
        out.append(f"the opening line reads {first['line']!r}: the "
                   f"scenario's first caption, its markup out")
    if first["title"] != "Forget Me Not" or first["reward"] != [2000004, 50]:
        out.append(f"the record reads {first['title']!r} {first['reward']}")
    if held["tiers"] != [[90, 110, 15], [70, 79, 5]]:
        out.append(f"the cure tiers read {held['tiers']}: each result's "
                   f"stability point inside an end component's range, "
                   f"best first")
    if held["set"] != [2000004, 150]:
        out.append(f"the set reward reads {held['set']}")
    # Build 196 names the stories' table without a date.
    undated = {name: rows for name, rows in CLIENT_TABLES.items()
               if not name.startswith("story_counseling_")}
    undated["story_counseling@story"] = CLIENT_TABLES[
        "story_counseling_261021@story"]
    read = game_client.counseling(_FakeClient(undated, CLIENT_TEXT))
    if [s["id"] for s in (read.get(int(ID)) or {}).get("scenarios", ())] \
            != ["1003_1"]:
        out.append(f"with the stories in story_counseling@story the reader "
                   f"gave {read}: the undated table, the one build 196 "
                   f"ships, is not read, and every combatant's counseling "
                   f"is empty")
    # A scenario of two openers, one a side, is read; one of two on the
    # same side is not a scenario the game could offer.
    for sides, kept in (("LR", ["1003_1"]), ("LL", [])):
        short = dict(CLIENT_TABLES)
        short["story_counseling_261021@story"] = [
            {"id": STORY, "info": json.dumps(_short_lines(sides))}]
        read = game_client.counseling(_FakeClient(short, CLIENT_TEXT))
        got = [(s["id"], len(s["choices"])) for s in
               (read.get(int(ID)) or {}).get("scenarios", ())]
        if got != [(k, 6) for k in kept]:
            out.append(f"a scenario of two openers on {sides} read as {got}: "
                       f"one a side is kept with its six options, any other "
                       f"two left out")
    return out


def _short_lines(sides):
    """A scenario's story of two openers on `sides`, four follow-ups."""
    return [_line(1, 0, sides[0], 50, "A<br>One."),
            _line(2, 0, sides[1], 45, "B<br>Two.")] + [
        _line(n, (n - 1) // 2, "L" if n % 2 else "R", 40, f"F{n}<br>Words.")
        for n in range(3, 7)]


def _coverage_failures():
    """Every scenario the client files is read, and kept by
    `known_counseling`: from the shipped copy, and from the installed
    client where there is one."""
    import game_client
    from game_data import from_client
    out = []
    real, game_client._facts = game_client._facts, None
    try:
        kept = game_client.known_counseling()
    finally:
        game_client._facts = real
    lost = sorted(set(from_client.COUNSELING) - set(kept))
    if lost:
        out.append(f"the shipped counseling of {lost} is dropped when it is "
                   f"read back: those combatants show none")
    install = game_client.find_install()
    if install is None:
        note("no game client installed, so its counseling was not held to "
             "what the reader makes of it")
        return out
    client = game_client.Client(install)
    read = game_client.counseling(client)
    for row in client.rows(game_client.COUNSELING_SETS):
        owner = str(row.get("link_char_base_id"))
        wanted = len(game_client._ids(row.get("link_counseling_archive_id")))
        if not owner.isdigit() or not wanted:
            continue
        got = len((read.get(int(owner)) or {}).get("scenarios", ()))
        if got != wanted:
            out.append(f"the client files {wanted} scenarios for {owner} and "
                       f"the reader keeps {got}: a shape it does not know, "
                       f"left off the tab (`COUNSELING_SHAPES`)")
    return out


# ---------------------------------------------------------- the capture

class _Message:
    def __init__(self, payload, from_client=False):
        self.from_client = from_client
        self.is_text = True
        self.text = json.dumps(payload)
        self.content = self.text.encode()


class _Flow:
    def __init__(self, payload, from_client=False):
        self.websocket = type(
            "W", (), {"messages": [_Message(payload, from_client)]})()


def _addon():
    import capture.manager as manager
    from .check_capture_history import addon_tables
    namespace = {}
    exec(compile(manager.addon_source(), str(manager.ADDON_PATH), "exec"),
         namespace)
    namespace.update(addon_tables())
    return namespace["Addon"](Path(tempfile.mkdtemp()),
                              log_callback=lambda *a, **k: None)


def _entry(res_id, picks):
    return {"res_id": res_id,
            "counseling_list": [{"counseling_id": f"{res_id}_1",
                                 "reward_get": True}],
            "counseling_choice_list": [{"counseling_id": f"{res_id}_1",
                                        "counseling_story_choice_list":
                                        picks}],
            "all_reward_get": False}


def _row(addon, res_id):
    return next((row for row in addon.character_data["characters"]
                 if row.get("res_id") == res_id and "id" not in row), None)


def _capture_failures():
    out = []
    addon = _addon()
    addon.inventory_data = {"piece_items": []}
    addon.character_data = {
        "characters": [
            # A partner card sharing the res_id, ahead of the combatant:
            # never patched.
            {"res_id": 1003, "id": 9, "lock": False},
            {"res_id": 1003, "exp": 1, "potential_node_ids": "[]",
             "friendship_exp": 100, "psychosis_id": None,
             "psychosis_recover_price_id": None}],
        "counseling_archive": [_entry(1003, {f"{STORY}_1": True})]}
    qid = [100]

    def ask(command, params, reply):
        qid[0] += 1
        cmd, _, inner = command.partition("/")
        addon.websocket_message(_Flow(
            [{"cmd": cmd, "qid": qid[0], "params": dict(params, cmd=inner)}],
            from_client=True))
        addon.websocket_message(_Flow([dict(reply, res="ok", qid=qid[0])]))

    # A Chaos run's close: 1003 broken down.
    ask("stage/clear_stage", {}, {
        "changed_counseling_archive_array": [
            _entry(1003, {f"{STORY}_1": True, f"{STORY}_5": True})],
        "psychosis_chars": [{"res_id": 1003, "psychosis_id": "psychosis_1",
                             "psychosis_recover_price_id": 61,
                             "psychosis_exp": 10000}]})
    if (_row(addon, 1003) or {}).get("psychosis_id") != "psychosis_1":
        out.append("a run's psychosis_chars did not reach the roster: a "
                   "combatant broken down is not shown awaiting counseling "
                   "until the next login")
    picks = addon.character_data["counseling_archive"][0][
        "counseling_choice_list"][0]["counseling_story_choice_list"]
    if f"{STORY}_5" not in picks:
        out.append("a run's changed_counseling_archive_array did not "
                   "replace its combatant's records")
    # The counseling, then its claim.
    ask("mentalclinic/recover_char_counseling", {"char_res_id": 1003}, {
        "counseling_archive": _entry(1003, {f"{STORY}_1": True,
                                            f"{STORY}_5": True,
                                            f"{STORY}_2": False,
                                            f"{STORY}_7": False}),
        "friendship_exp": 115})
    row = _row(addon, 1003) or {}
    if row.get("psychosis_id") or row.get("psychosis_recover_price_id"):
        out.append("a counseling's reply left the breakdown on the roster: "
                   "the combatant stays red after it is cured")
    if row.get("psychosis_exp") != 0:
        out.append(f"a counseling left the gauge at {row.get('psychosis_exp')}"
                   f", not 0: Stress left reads 0 until the next login")
    if row.get("friendship_exp") != 115:
        out.append(f"a counseling's friendship_exp did not reach the roster "
                   f"(it reads {row.get('friendship_exp')})")
    partner = next(r for r in addon.character_data["characters"] if "id" in r)
    if set(partner) != {"res_id", "id", "lock"}:
        out.append("a counseling patched a partner card's row sharing the "
                   "combatant's res_id")
    picks = addon.character_data["counseling_archive"][0][
        "counseling_choice_list"][0]["counseling_story_choice_list"]
    if picks.get(f"{STORY}_7") is not False:
        out.append("a counseling's counseling_archive did not replace its "
                   "combatant's records: the options just picked read new")
    ask("mentalclinic/get_counseling_reward", {"char_res_id": 30115}, {
        "counseling_archive": _entry(30115, {"counseling_30115_01_1": True})})
    if [e["res_id"] for e in addon.character_data["counseling_archive"]] \
            != [1003, 30115]:
        out.append("a combatant's first record was not added to the list")
    addon._save_data()
    saved = json.loads(Path(addon.saved_path).read_text(encoding="utf-8"))
    if len(saved["characters"].get("counseling_archive") or ()) != 2:
        out.append("the snapshot does not carry the folded records")
    return out


# ------------------------------------------------------------ the model

def _held(stabilities=None):
    """One combatant's counseling, two scenarios, in the reader's shape:
    every follow-up adds 40 to its opener's stability, follow-up 5 adds
    60 (a cure past 100)."""
    def scenario(n):
        choices = []
        for number in range(1, 13):
            parent = 0 if number <= 4 else (number - 3) // 2
            side = ("L" if number <= 2 else "R") if not parent \
                else ("L" if number % 2 else "R")
            stability = (stabilities or {}).get(number, 60 if number == 5
                                                else 40 if parent else 45)
            choices.append([number, parent, side, f"label{number}",
                            f"words{number}", stability, 2000004, 5])
        return {"id": f"{ID}_{n}", "story": f"counseling_{ID}_0{n}",
                "title": f"Scenario {n}", "line": "", "reward": [2000004, 50],
                "choices": choices}
    return {"scenarios": [scenario(1), scenario(2)],
            "tiers": [[90, 110, 15], [0, 89, 1]], "set": [2000004, 150]}


def _model_failures():
    import epione
    out = []
    first = f"counseling_{ID}_01"
    raw = {"characters": {
        "characters": [{"res_id": 1003, "psychosis_id": "p"},
                       {"res_id": 1003, "id": 1, "psychosis_id": "p"}],
        "counseling_archive": [{
            "res_id": 1003,
            "counseling_list": [{"counseling_id": f"{ID}_1",
                                 "reward_get": False}],
            "counseling_choice_list": [{
                "counseling_id": f"{ID}_1", "counseling_story_choice_list": {
                    f"{first}_1": True, f"{first}_5": True,
                    f"{first}_3": False, f"{first}_9": False}}],
            "all_reward_get": False}]}}
    people = epione.combatants(raw, {"Nia": 1003, "Nobody": 1}, {1003: _held()})
    if [p.name for p in people] != ["Nia"]:
        return [f"combatants listed {[p.name for p in people]}: one the "
                f"client gives no counseling has nothing to list"]
    nia = people[0]
    if (nia.done, nia.total) != (4, 24):
        out.append(f"Nia counts {nia.done}/{nia.total}, not 4/24: an option "
                   f"picked counts whether or not its reward is claimed")
    if nia.unclaimed != {2000004: 60}:
        out.append(f"Nia's rewards waiting read {nia.unclaimed}, not 60 (two "
                   f"options picked unclaimed, and the record played "
                   f"unclaimed)")
    if nia.left != {2000004: 20 * 5 + 50 + 150}:
        out.append(f"Nia's rewards left read {nia.left}: twenty options, the "
                   f"unplayed record and the set")
    if not nia.awaiting:
        out.append("a combatant whose roster row carries a psychosis_id "
                   "does not read awaiting counseling")
    scenario = nia.scenarios[0]
    opener = scenario.openers[0]
    if [k.result for k in opener.follow_ups] != [105, 85] \
            or opener.left != 1:
        out.append(f"opener 1's follow-ups read results "
                   f"{[k.result for k in opener.follow_ups]} and "
                   f"{opener.left} left: a cure is the two stabilities "
                   f"added, and a picked follow-up is not left")
    if [o.left for o in scenario.openers] != [1, 2, 1, 2]:
        out.append(f"the openers' follow-ups left read "
                   f"{[o.left for o in scenario.openers]}")
    if epione.tier(105, nia.tiers) != 0 or epione.tier(85, nia.tiers) != 1:
        out.append("a cure result's tier is not the band it falls in")
    # A partner card's row breaking down says nothing of the combatant.
    raw["characters"]["characters"][0]["psychosis_id"] = None
    if epione.combatants(raw, {"Nia": 1003}, {1003: _held()})[0].awaiting:
        out.append("a partner card's psychosis_id reads its combatant as "
                   "awaiting counseling")
    return out


# --------------------------------------------------------- the whiffs

def _value_iteration(offers):
    """{left: whiffs to come} for every state, by iterating the
    expectation to a fixed point -- the same quantity `whiffs_to_come`
    solves in closed form, reached another way."""
    states = list(product(range(3), repeat=4))
    value = dict.fromkeys(states, 0.0)
    # A dead pair is at most half the offers, so each round halves what
    # is left to converge at worst.
    for _ in range(300):
        new = {}
        for state in states:
            if not any(state):
                new[state] = 0.0
                continue
            total = 0.0
            for pair in offers:
                moves = [value[state[:k] + (state[k] - 1,) + state[k + 1:]]
                         for k in pair if state[k]]
                total += (min(moves) if moves else 1 + value[state]) \
                    / len(offers)
            new[state] = total
        value = new
    return value


def _only_pair_failures():
    """A scenario of two openers is advised on unasked, on its two cards,
    with no count of whiffs; one of four waits for its marks."""
    import epione
    from views import epione as view
    out = []
    scenario = {"id": f"{ID}_1", "story": STORY, "title": "Short", "line": "",
                "reward": [2000004, 50], "choices": [
                    [1, 0, "L", "A", "one", 50, 2000004, 10],
                    [2, 0, "R", "B", "two", 45, 2000004, 10],
                    [3, 1, "L", "C", "three", 30, 2000004, 10],
                    [4, 1, "R", "D", "four", 50, 2000004, 10],
                    [5, 2, "L", "E", "five", 50, 2000004, 10],
                    [6, 2, "R", "F", "six", 20, 2000004, 10]]}
    held = dict(_held(), scenarios=[scenario])

    def ends(picked):
        raw = {"characters": {"counseling_archive": [{
            "res_id": 1003, "counseling_choice_list": [{
                "counseling_id": f"{ID}_1", "counseling_story_choice_list":
                {f"{STORY}_{n}": True for n in picked}}]}]}}
        nia = epione.combatants(raw, {"Nia": 1003}, {1003: held})[0]
        short = nia.scenarios[0]
        advice = view.advice_for(short, 0, None)
        cards = view.carded(short)
        if [c and c.option.number for c in cards] != [1, None, 2, None]:
            out.append(f"two openers take the cards "
                       f"{[c and c.option.number for c in cards]}: the first "
                       f"of each side")
        if any(view.markable(short, slot) for slot in range(view.CARDS)):
            out.append("a card of a scenario with nothing dealt can be "
                       "marked offered")
        if view.note(nia) != view.NOTE_ONLY_PAIR:
            out.append(f"the note over two-opener scenarios reads "
                       f"{view.note(nia)!r}, asking for marks")
        if advice is None:
            return None
        drawn = [view.card_lines(nia, card, advice, True)
                 for card in cards if card]
        if any(offered for _lines, offered in drawn):
            out.append("a card of a scenario with nothing dealt reads as "
                       "marked offered")
        return [lines[-1][0][0][0] for lines, _offered in drawn]

    # The best new cure first (1 and 4, 100), then what is left; all
    # picked, the best cure of all.
    for picked, want in (((), [view.PICK_THIS, "six"]),
                         ((1, 3, 4), [view.NOTHING_NEW, view.PICK_THIS]),
                         ((1, 2, 3, 4, 5, 6),
                          [view.NOTHING_NEW_ADVISED % 100,
                           view.NOTHING_NEW])):
        got = ends(picked)
        if got != want:
            out.append(f"with {picked} picked the two cards end on {got}, "
                       f"not {want}: which of the two openers always offered "
                       f"to pick, unasked")
    full = epione.combatants({}, {"Nia": 1003}, {1003: _held()})[0]
    if epione.only_pair(full.scenarios[0]) is not None \
            or view.advice_for(full.scenarios[0], 0, None) is not None \
            or view.markable(full.scenarios[0], 1) is None \
            or view.note(full) != view.NOTE:
        out.append("a scenario of four openers is advised on before the two "
                   "offered are marked")
    return out


def _whiff_failures():
    import epione
    out = []
    for pairing in (epione.ONE_PER_SIDE, epione.ANY_TWO):
        offers = tuple(epione.pairs("LLRR", pairing))
        if len(offers) != (4 if pairing == epione.ONE_PER_SIDE else 6):
            out.append(f"{pairing} offers {len(offers)} pairs")
            continue
        truth = _value_iteration(offers)
        wrong = [state for state, value in truth.items()
                 if abs(epione.whiffs_to_come(state, offers) - value) > 1e-6]
        if wrong:
            state = wrong[0]
            out.append(f"{pairing}: the whiffs to come at {state} read "
                       f"{epione.whiffs_to_come(state, offers):.4f} where "
                       f"iterating the expectation gives {truth[state]:.4f} "
                       f"({len(wrong)} states disagree)")
    # Advice, one per side: openers 1 and 2 on the left.
    stab = dict.fromkeys(range(1, 5), 45)
    stab.update(dict.fromkeys(range(5, 13), 40))
    stab[10] = 50        # opener 3's second follow-up cures best
    held = _held(stab)
    first = f"counseling_{ID}_01"

    def advise(picked, offered):
        raw = {"characters": {"counseling_archive": [{
            "res_id": 1003, "counseling_choice_list": [{
                "counseling_id": f"{ID}_1", "counseling_story_choice_list":
                {f"{first}_{n}": True for n in picked}}]}]}}
        nia = epione.combatants(raw, {"Nia": 1003}, {1003: held})[0]
        return epione.advice(nia.scenarios[0], offered)

    # Left (1, 2, 2, 2): picking opener 1 strands the left side on one
    # opener; picking 3 keeps both sides two openers deep.
    got = advise((1, 5), (1, 3))
    if got.opener != 3 or got.whiff:
        out.append(f"with opener 1 a follow-up short and opener 3 untouched, "
                   f"offered both, the advice picks {got.opener}: the pick "
                   f"leaving fewer whiffs to come is 3")
    elif got.follow_up != 10:
        out.append(f"the advised follow-up is {got.follow_up}, not 10: of "
                   f"the follow-ups not yet picked, the one curing most")
    # Fresh: 1 and 2 leave as many whiffs; 3 is the right side's.
    got = advise((), (2, 3))
    if got.opener != 3:
        out.append(f"with two openers leaving as many whiffs, the advice "
                   f"picks {got.opener}, not the one whose best new "
                   f"follow-up cures more (3)")
    # Nothing new on either: the best cure.
    got = advise((1, 5, 6, 3, 9, 10), (1, 3))
    if not got.whiff or (got.opener, got.follow_up) != (3, 10):
        out.append(f"offered two openers with nothing left, the advice reads "
                   f"{got}: a whiff, picking the best cure")
    return out


# ----------------------------------------------------- the breakdown gauge

# (old, new) replacements made in the backfill's text before it runs:
# how a fault breaks a script `faults.py` cannot import by name.
_BACKFILL_BREAKS = []


def _backfill():
    """`docs/chaos_runs_stress.py`, loaded from its file."""
    path = Path(__file__).resolve().parent.parent / "docs" / \
        "chaos_runs_stress.py"
    source = path.read_text(encoding="utf-8")
    for old, new in _BACKFILL_BREAKS:
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    spec = importlib.util.spec_from_loader("chaos_runs_stress", loader=None)
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(path)
    exec(compile(source, str(path), "exec"), module.__dict__)
    return module


def _backfill_reads_every_reply():
    _BACKFILL_BREAKS.append(
        ('asked.get(data.get("qid")) != CHAOS_CLOSES', "False"))


def _backfill_overwrites_stress():
    _BACKFILL_BREAKS.append(("if RUN_STRESS not in run and run.get",
                             "if run.get"))


def _backfill_writes_a_run_lost():
    _BACKFILL_BREAKS.append(("    if problems:\n        tmp.unlink()",
                             "    if False:\n        tmp.unlink()"))


def _gauge_failures():
    import chaos_store
    import epione
    import capture.manager as manager
    from views import epione as view
    # The script as a capture runs it, from the file the manager names:
    # where `faults.py` breaks it.
    space = {}
    exec(compile(manager.addon_source(), str(manager.ADDON_PATH), "exec"),
         space)
    addon = SimpleNamespace(**space)
    out = []
    if addon.RUN_STRESS != epione.RUN_STRESS:
        out.append(f"the capture files a run's stress under "
                   f"{addon.RUN_STRESS!r} and the tab reads "
                   f"{epione.RUN_STRESS!r}: every Apx. runs reads -")
    import weekly_reset
    pairs = {"GAUGE_FULL": epione.GAUGE_FULL,
             "GAUGE_PER_STRESS": epione.PER_STRESS,
             "GAUGE_PER_COLLAPSE": epione.PER_COLLAPSE,
             "GAUGE_PER_CRASH": epione.PER_CRASH,
             "GAUGE_DAY_LIMIT": epione.DAY_LIMIT,
             "GAUGE_DAY_EPOCH": weekly_reset.DAY_EPOCH,
             "GAUGE_DAY": weekly_reset.DAY}
    for name, value in pairs.items():
        if getattr(addon, name, None) != value:
            out.append(f"the capture's {name} is {getattr(addon, name, None)}"
                       f" where the program's copy is {value}: the gauges it "
                       f"moves at a close part from the tab's figures")
    # A close's charge: the newest captures' own (2026-12-07), Rei with
    # a Breakdown and a Link Crash from 992, Sereniel's 15.06 stress
    # rounded down, on a new day; then the day's limit, and one
    # awaiting counseling left alone.
    at = 1796605787
    cases = [
        ({"psychosis_exp": 992, "psychosis_exp_today": 79,
          "psychosis_day_id": 1430}, [50, 1, 1],
         {"psychosis_exp": 10000, "psychosis_exp_today": 9008,
          "psychosis_day_id": 1436}),
        ({"psychosis_exp": 1650, "psychosis_exp_today": 422,
          "psychosis_day_id": 1397}, [15.06, 0, 0],
         {"psychosis_exp": 1951, "psychosis_exp_today": 301,
          "psychosis_day_id": 1436}),
        ({"psychosis_exp": 0, "psychosis_exp_today": 9000,
          "psychosis_day_id": 1436}, [100, 0, 0],
         {"psychosis_exp": 1000, "psychosis_exp_today": 10000,
          "psychosis_day_id": 1436}),
        ({"psychosis_exp": 10000, "psychosis_id": "p",
          "psychosis_day_id": 1436}, [30, 0, 0], None)]
    for row, member, want in cases:
        got = addon._gauge_after(row, member, at)
        if got != want:
            out.append(f"a close charging {member} to {row} gives {got}, not "
                       f"{want} (`_gauge_after`)")
    if addon._gauge_after({"psychosis_exp": 0}, [1, 0, 0],
                          weekly_reset.DAY_EPOCH + 1436 * weekly_reset.DAY
                          - 1)["psychosis_day_id"] != 1435:
        out.append("a close a second before the daily reset counted on the "
                   "day after")
    got = {res_id: epione.stress_left(gauge) for res_id, gauge in
           ((1, 0), (2, 9990), (3, 9981), (4, 10000), (5, 12000))}
    if got != {1: 500, 2: 1, 3: 1, 4: 0, 5: 0}:
        out.append(f"stress left reads {got}, not 500 at an empty gauge, 1 "
                   f"at 9990 and at 9981 (a part of a stress still breaks), "
                   f"0 full: 20 a stress, 10000 full")
    if epione.stress_left(100, awaiting=True) != 0 or \
            epione.runs_left(100, 900, awaiting=True) != 0:
        out.append("a combatant broken down reads stress or runs left")
    got = (epione.runs_left(9000, 400), epione.runs_left(9000, 500),
           epione.runs_left(9999, 5000), epione.runs_left(9000, None))
    if got != (3, 2, 1, None):
        out.append(f"runs left at 9000 by 400 and 500 a run, at 9999 by "
                   f"5000, and with no average, read {got}, not 3, 2, 1 "
                   f"and None: a run that fills the gauge is counted")
    runs = [{"closed": 1, "stress": {"7": [40, 0, 0], "8": [10, 1, 1]}},
            {"closed": 2, "stress": {"7": [60, 1, 0]}},
            {"closed": 3, "stress": {"7": [500, 0, 0]}, "lost": [9]},
            {"closed": 4, "stress": {"7": [500, 0, 0]}, "gave_up": True},
            {"closed": 5}]
    got = epione.average_gains(runs)
    if got != {7: 2250.0, 8: 2700.0}:
        out.append(f"the averages read {got}, not 2250 for 7 (800 and "
                   f"3700, the runs lost or left out) and 2700 for 8 (a "
                   f"Breakdown 2500, a Link Crash not counted)")
    raw = {"characters": {"characters": [
        {"res_id": 7, "psychosis_exp": 9000},
        {"res_id": 7, "id": 3, "psychosis_exp": 0},
        {"res_id": 8, "psychosis_exp": 100, "psychosis_id": "p"}]}}
    if epione.gauges(raw) != {7: 9000, 8: 100}:
        out.append(f"the gauges read {epione.gauges(raw)}: a partner "
                   f"card's row read over its combatant's")

    class Person:
        def __init__(self, name, awaiting=False):
            self.name, self.done, self.total = name, 1, 2
            self.awaiting, self.unclaimed = awaiting, False
    people = {7: Person("Gamma"), 8: Person("Zeta", awaiting=True)}
    bare = {9: "Alpha"}
    gauges = {7: 9000, 8: 100}
    rows = view.list_rows(people, bare, (view.LEFT_COLUMN, False),
                          gauges, {7: 400})
    got = [(r[0], r[5], r[6]) for r in rows]
    if got != [(8, 0, 0), (7, 50, 3), (9, None, None)]:
        out.append(f"the list by stress left reads {got}: the nearest a "
                   f"breakdown first, a combatant with no gauge last")
    rows = view.list_rows(people, bare, (view.RUNS_COLUMN, False),
                          gauges, {7: 400})
    if [r[0] for r in rows] != [8, 7, 9]:
        out.append(f"the list by runs left reads {[r[0] for r in rows]}, "
                   f"not 8, 7, 9")
    if view.number_words(None) != view.NO_GAUGE or \
            view.number_words(3) != "3":
        out.append("a gauge column's words lost their - or their number")

    # The backfill: a debug capture's close found by its second, a run
    # without stress given it, one with stress left alone.
    tool = _backfill()
    lines = [
        {"direction": "client_to_server", "data": [
            {"cmd": "stage", "qid": 5, "params": {"cmd": "clear_stage"}}]},
        {"direction": "server_to_client", "data": {
            "qid": 5, "service_server_time": 100, "stage_chars": [
                {"res_id": 7, "stress_up_value": 33.333,
                 "collapse_experience_count": 1,
                 "link_crash_experience_count": 0}]}},
        {"direction": "client_to_server", "data": [
            {"cmd": "stage", "qid": 6, "params": {"cmd": "enter_spot"}}]},
        {"direction": "server_to_client", "data": {
            "qid": 6, "service_server_time": 200, "stage_chars": [
                {"res_id": 7, "stress_up_value": 9}]}}]
    blob = gzip.compress("\n".join(json.dumps(x) for x in lines).encode())
    found = tool.closes(blob)
    if found != {100: {"7": [33.33, 1, 0]}}:
        out.append(f"the backfill read {found} off a capture: only a "
                   f"stage/clear_stage reply is a close")
    before = [{"closed": 100, "paid": [1]},
              {"closed": 300, "stress": {"7": [1, 0, 0]}},
              {"closed": 400}]
    new, count = tool.added(before, {**found, 300: {"7": [9, 9, 9]}})
    if count != 1 or new[0].get("stress") != {"7": [33.33, 1, 0]} or \
            new[1]["stress"] != {"7": [1, 0, 0]} or "stress" in new[2]:
        out.append(f"the backfill gave {count} runs their stress, as "
                   f"{new}: only a run without it whose close is held")
    folder = Path(tempfile.mkdtemp(prefix="epione_backfill_"))
    chaos_store.path_in(folder).parent.mkdir(parents=True)
    problem = tool.write(folder, new, before)
    back, _note = chaos_store.read(folder)
    if problem or back != new:
        out.append(f"the backfill's write read back {back} ({problem})")
    if tool.write(folder, new[1:], before) is None:
        out.append("the backfill wrote a file that lost a run")
    return out


def run():
    add_source_to_path()
    return (_reader_failures() + _coverage_failures() + _capture_failures()
            + _model_failures() + _only_pair_failures()
            + _whiff_failures() + _gauge_failures())


FAULTS = [
    ("the story line's stability over the table's", "game_client:_counseling_scenario",
     "held if isinstance(held, int) else _figure(row.get(\"opt\")) or 0",
     "_figure(row.get(\"opt\")) or 0", "opener 1's stability"),
    ("the oldest story table read", "game_client:counseling",
     "    for _, name in dated:", "    for _, name in dated[::-1]:",
     "no scenario of the right shape"),
    ("the undated story table missed", "game_client:COUNSELING_STORIES",
     'COUNSELING_STORIES = re.compile(r"story_counseling(?:_(\\d+))?@story")',
     'COUNSELING_STORIES = re.compile(r"story_counseling_(\\d+)@story")',
     "the undated table"),
    ("a short scenario kept", "game_client:_counseling_scenario",
     "or len(choices) != 3 * len(openers)", "or False",
     "the reader kept scenarios"),
    ("the two-opener scenarios left out", "game_client:COUNSELING_SHAPES",
     '("LLRR", "LR")', '("LLRR",)', "a scenario of two openers on LR"),
    ("any two openers kept", "game_client:COUNSELING_SHAPES",
     '("LLRR", "LR")', '("LLRR", "LR", "LL")',
     "a scenario of two openers on LL"),
    ("the short scenarios dropped on reading back",
     "game_client:known_counseling",
     'len(s["choices"]) in COUNSELING_OPTIONS', 'len(s["choices"]) == 12',
     "is dropped when it is read back"),
    ("a two-opener scenario waiting for its marks", "epione:only_pair",
     "return numbers if len(numbers) == 2 else None", "return None",
     "asking for marks"),
    ("a whiff count on the only pair", "views.epione:_last_words",
     "    if only:\n", "    if False:\n", "the two cards end on"),
    ("the last caption read", "game_client:_counseling_scenario",
     "line = next((clean(row.get(\"text_en\")) for row in lines",
     "line = next((clean(row.get(\"text_en\")) for row in lines[::-1]",
     "the opening line"),
    ("a run's breakdowns ignored", "capture.addon:Addon",
     '        broken = data.get("psychosis_chars")',
     "        broken = None", "psychosis_chars did not reach"),
    ("a run's changed records ignored", "capture.addon:Addon",
     '        entries = data.get("changed_counseling_archive_array")',
     "        entries = None", "changed_counseling_archive_array did not"),
    ("a counseling not ending the breakdown", "capture.addon:Addon",
     '            fields = {"psychosis_id": None, "psychosis_recover_price_id": None,',
     "            fields = {", "left the breakdown"),
    ("a counseling never tracked", "capture.addon:Addon",
     "                    self.pending_counselings[qid] = int(res_id)",
     "                    pass", "left the breakdown"),
    ("a partner card patched", "capture.addon:Addon",
     '            if (isinstance(row, dict) and "id" not in row\n',
     "            if (isinstance(row, dict)\n", "partner card's row"),
    ("a counseling leaving the gauge full", "capture.addon:Addon",
     ',\n                      "psychosis_exp": 0}', "}",
     "a counseling left the gauge"),
    ("a close's stress rounded up", "capture.addon:_gauge_after",
     "round(stress * 100) * GAUGE_PER_STRESS // 100",
     "-(-round(stress * 100) * GAUGE_PER_STRESS // 100)",
     "a close charging [15.06"),
    ("the day's limit ignored", "capture.addon:_gauge_after",
     ", GAUGE_DAY_LIMIT - today)", ")", "a close charging [100"),
    ("the capture's stress weight drifted", "capture.addon:GAUGE_PER_STRESS",
     "GAUGE_PER_STRESS = 20", "GAUGE_PER_STRESS = 25",
     "the capture's GAUGE_PER_STRESS"),
    ("the gauge's day from midnight UTC", "capture.addon:GAUGE_DAY_EPOCH",
     "GAUGE_DAY_EPOCH = 1672509600", "GAUGE_DAY_EPOCH = 1672531200",
     "the capture's GAUGE_DAY_EPOCH"),
    ("an unclaimed pick not counted", "epione:_combatant",
     "wire in picked, picked.get(wire) is True",
     "picked.get(wire) is True, picked.get(wire) is True",
     "Nia counts"),
    ("a record played counted as left", "epione:_combatant",
     "is_played = scenario[\"id\"] in played",
     "is_played = False", "rewards waiting read"),
    ("a partner's breakdown read", "epione:combatants",
     'if isinstance(row, dict) and "id" not in row\n',
     "if isinstance(row, dict)\n", "a partner card's psychosis_id"),
    ("a dead pair's chance halved", "epione:whiffs_to_come",
     "dead = sum(share for i, j in offers if not left[i] and not left[j])",
     "dead = sum(share / 2 for i, j in offers if not left[i] and not left[j])",
     "whiffs to come at"),
    ("the worse pick taken", "epione:advice",
     "opener = min(open_, key=lambda n: (round(whiffs[n], 9), -best_new(n),",
     "opener = max(open_, key=lambda n: (round(whiffs[n], 9), -best_new(n),",
     "the advice picks"),
    ("the tie broken the wrong way", "epione:advice",
     "-best_new(n),", "best_new(n),", "leaving as many whiffs"),
    ("the stress left rounded down", "epione:stress_left",
     "math.ceil((GAUGE_FULL - gauge) / PER_STRESS)",
     "(GAUGE_FULL - gauge) // PER_STRESS", "stress left reads"),
    ("a lost run averaged in", "epione:average_gains",
     'run.get("lost") or', "False or", "the averages read"),
    ("a Breakdown left out of a run's gain", "epione:run_gain",
     "PER_STRESS * stress + PER_COLLAPSE * collapses",
     "PER_STRESS * stress", "the averages read"),
    ("a Link Crash counted as a Breakdown", "epione:run_gain",
     "stress, collapses = member[0], member[1]",
     "stress, collapses = member[0], member[1] + member[2]",
     "the averages read"),
    ("a partner card's gauge read", "epione:gauges",
     'and "id" not in row', "", "a partner card's row read"),
    ("the gauge's sort by name", "views.epione:list_rows",
     "rows.sort(key=lambda r: (r[at] is None, r[at] or 0, r[1].lower()),",
     "rows.sort(key=lambda r: (r[at] is None, r[1].lower()),",
     "the list by stress left"),
    ("the backfill reading every reply", _backfill_reads_every_reply,
     None, None, "only a stage/clear_stage reply"),
    ("the backfill overwriting stress", _backfill_overwrites_stress,
     None, None, "only a run without it"),
    ("the backfill writing a run lost", _backfill_writes_a_run_lost,
     None, None, "lost a run"),
    ("a whiff's pick not the best cure", "epione:advice",
     "key=lambda pick: pick[1].result)", "key=lambda pick: -pick[1].result)",
     "nothing left, the advice"),
]
