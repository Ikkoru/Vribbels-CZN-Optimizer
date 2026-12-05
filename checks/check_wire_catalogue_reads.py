"""The wire catalogue's report reads the keys off the addon itself.

`docs/wire_catalogue.py` derives what the capture reads from the
addon's source, by pattern, and reports every other key the wire sent
as unread. Pointed at the wrong file, or at a source whose reads no
longer match its patterns, it finds next to nothing and reports almost
the whole wire as unread -- which reads as a finding, not as a fault.

So: the file it reads is the one the capture runs (`capture.manager`'s
`ADDON_PATH`), and among the keys it finds are a few the addon has
always read, one from each part of `_handle_server_payload`'s reading.
"""

import sys

from ._harness import REPO_ROOT, add_source_to_path

NAME = "the wire catalogue reads the addon's keys"

# Read by the addon in its inventory, roster, schedule, shop, mission,
# Galactic Disaster and Offensive sections.
SENTINELS = ("piece_items", "characters", "event_schedules", "shop_list",
             "mission_entities", "disaster_entities", "remnants_entities")


def _catalogue():
    docs = str(REPO_ROOT / "docs")
    if docs not in sys.path:
        sys.path.insert(0, docs)
    import wire_catalogue
    return wire_catalogue


def run():
    add_source_to_path()
    from capture.manager import ADDON_PATH
    catalogue = _catalogue()
    failures = []
    if catalogue.ADDON.resolve() != ADDON_PATH.resolve():
        failures.append(
            f"docs/wire_catalogue.py reads {catalogue.ADDON}, and the "
            f"capture runs {ADDON_PATH}. Its report would call nearly "
            f"every key on the wire unread.")
    found = catalogue.keys_the_addon_reads()
    missing = [key for key in SENTINELS if key not in found]
    if missing:
        failures.append(
            f"docs/wire_catalogue.py finds the addon reading none of "
            f"{missing}, which it has always read: its patterns no longer "
            f"match how the addon reads a payload (a receiver named other "
            f"than CARRIER's names, say), and its report calls those keys "
            f"unread.")
    return failures


def _pointed_at_the_manager():
    _catalogue().ADDON = REPO_ROOT / "Vribbels" / "capture" / "manager.py"


def _a_receiver_unknown():
    catalogue = _catalogue()
    catalogue.CARRIER = r"(?:carrier|raw)"
    catalogue.READS[:] = [
        catalogue.re.compile(r"\b" + catalogue.CARRIER
                             + r"\s*\.\s*get\(\s*[\"']([a-z_][a-z0-9_]*)[\"']")]


FAULTS = [
    ("the catalogue pointed at manager.py", _pointed_at_the_manager,
     None, None, "and the capture runs"),
    ("the catalogue blind to `data`", _a_receiver_unknown, None, None,
     "finds the addon reading none of"),
]
