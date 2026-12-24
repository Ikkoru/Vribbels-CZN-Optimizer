"""Favorite Presents: how many of a combatant's gift rewards are
collected.

A combatant has four Favorite Presents, each paying a reward once when
given and claimed. The login's `characters.archive_gift_data` holds a
row per combatant ever gifted anything: `item_id_list` every present
given, `reward_received_item_id_list` those whose reward is claimed. A
present given whose reward still waits is in the first list only, so
the count is the second's.

No Tk: the Combatants tab and `checks/check_presents.py` read through
this.
"""

ROWS_FIELD = "archive_gift_data"
CLAIMED_FIELD = "reward_received_item_id_list"

# How many Favorite Presents a combatant has: every set of the game
# client's `favorite_gift_collection@favorite_gift_collection_set`
# lists four, which `check_presents` holds.
TOTAL = 4


def counts(raw_data):
    """{res_id: rewards claimed}, or None where the snapshot does not
    carry the rows at all.

    {} and None differ: an account that has gifted no one has the
    field and no rows, and each of its combatants reads 0.
    """
    held = (raw_data or {}).get("characters")
    rows = held.get(ROWS_FIELD) if isinstance(held, dict) else None
    if not isinstance(rows, dict):
        return None
    out = {}
    for res_id, row in rows.items():
        claimed = row.get(CLAIMED_FIELD) if isinstance(row, dict) else None
        if str(res_id).isdigit() and isinstance(claimed, list):
            out[int(res_id)] = len(set(claimed))
    return out
