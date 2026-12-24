"""Favorite Presents: rewards claimed, not presents given.

The Combatants list's present column counts what `presents.counts`
reads off the login's `characters.archive_gift_data`. Four ways to draw
a number that looks right:

1. **Counting the presents given.** A row lists every present a
   combatant was ever handed, favorites or not, beside the rewards
   claimed, and only the second list is the column's.
2. **An account that gifted no one read as no data**, or the reverse: a
   snapshot without the rows says `-`, a combatant without a row 0.
3. **A capture's own changes dropped.** Giving a present and claiming a
   reward each answer with that combatant's row alone, and nothing
   sends the whole again until the next login. The tab must redraw for
   it too: its live refresh is gated on `views.heroes.display_signature`.
4. **The out-of-four**: the game client lists four a combatant.

No Tk and no snapshot; the last part reads the installed client.
"""

import re
import tempfile
from pathlib import Path
from types import SimpleNamespace

from ._harness import add_source_to_path, note

NAME = "the Favorite Presents column"

CLIENT_TABLE = "favorite_gift_collection@favorite_gift_collection_set"


def _row(res_id, given, claimed):
    return {"char_res_id": res_id, "item_id_list": given,
            "reward_received_item_id_list": claimed,
            "all_reward_get": len(claimed) == 4}


def _snapshot(rows):
    return {"characters": {"archive_gift_data": rows}}


def _reads():
    import presents
    from views import heroes as view
    out = []
    held = presents.counts(_snapshot({
        "1003": _row(1003, [1, 2, 3, 4, 5, 6], [1, 2]),
        "1004": "not a row"}))
    if held != {1003: 2}:
        out.append(f"a combatant given 6 presents with 2 rewards claimed "
                   f"counts {held}, not {{1003: 2}}.")
    for raw, want, what in ((None, None, "no snapshot"),
                            ({}, None, "a snapshot with no characters"),
                            ({"characters": {}}, None,
                             "a snapshot without the rows"),
                            (_snapshot({}), {}, "an account gifting no one")):
        got = presents.counts(raw)
        if got != want:
            out.append(f"{what} reads {got}, not {want}.")
    who = SimpleNamespace(res_id=1003)
    other = SimpleNamespace(res_id=1004)
    for gifts, info, want in ((held, who, "2/4"), ({}, other, "0/4"),
                              (None, who, "-"), (held, None, "-")):
        got = view.present_cell(gifts, info)[1]
        if got != want:
            out.append(f"with {gifts} the cell of {info} reads {got!r}, "
                       f"not {want!r}.")
    return out


def _a_claim_is_merged():
    """The two replies' row reaches the held login's, and only its own."""
    from .check_capture_rewards import _build_addon
    out = []
    kept = _row(1003, [1], [1])
    with tempfile.TemporaryDirectory() as tmp:
        addon = _build_addon(Path(tmp), [])
        addon.character_data = {"archive_gift_data": {"1003": kept}}
        for qid, claimed in ((1, []), (2, [7, 8, 9, 10])):
            row = _row(30142, [7, 8, 9, 10], claimed)
            addon._handle_server_payload(
                {"res": "ok", "qid": qid, "archive_gift": row}, 100)
            held = addon.character_data["archive_gift_data"]
            if held.get("30142") != row:
                out.append(f"a reply carrying a combatant's presents left "
                           f"its row at {held.get('30142')}: the column "
                           f"stays as the login had it.")
        if held.get("1003") != kept:
            out.append("merging one combatant's presents lost another's.")
    return out


def _a_claim_redraws():
    """The tab's live refresh sees a claim, and nothing else moved."""
    from views import heroes as view

    class Anything:
        def __getattr__(self, _name):
            return ""

    base = SimpleNamespace(user_info=Anything(), character_info={},
                           fragments=[], characters={})
    seen = []
    for claimed in ([1], [1, 2]):
        base.raw_data = _snapshot({"1003": _row(1003, [1, 2], claimed)})
        seen.append(view.display_signature(base))
    if seen[0] == seen[1]:
        return ["a present's reward claimed during a capture does not change "
                "`display_signature`, so the list keeps its old count."]
    return []


def _listed(row):
    return re.findall(r"\w+",
                      row.get("link_favorite_gift_collection_id") or "")


def _the_client_lists_four():
    import game_client
    import presents
    if game_client.find_install() is None:
        note("no game client installed, so how many Favorite Presents a "
             "combatant has was not held to one")
        return []
    odd = sorted(str(row.get("id")) for row in
                 game_client.Client().rows(CLIENT_TABLE)
                 if len(_listed(row)) != presents.TOTAL)
    if odd:
        return [f"the client does not list {presents.TOTAL} Favorite "
                f"Presents for {odd[:5]}, so the column's total is wrong "
                f"for them."]
    return []


def run():
    add_source_to_path()
    return [*_reads(), *_a_claim_is_merged(), *_a_claim_redraws(),
            *_the_client_lists_four()]


def _three_presents():
    import presents
    presents.TOTAL = 3


FAULTS = [
    ("the presents given counted", "presents:counts",
     "row.get(CLAIMED_FIELD)", 'row.get("item_id_list")',
     "with 2 rewards claimed"),
    ("no rows read as a zero for everyone", "presents:counts",
     "        return None\n", "        return {}\n",
     "a snapshot without the rows"),
    ("a claim's row not merged", "capture.addon:Addon",
     '            held[str(row["char_res_id"])] = row\n',
     "            pass\n", "the column stays as the login had it"),
    ("the live refresh blind to a claim", "views.heroes:display_signature",
     "        gifts,\n", "", "the list keeps its old count"),
    ("three presents a combatant", _three_presents, None, None,
     "the column's total is wrong"),
]
