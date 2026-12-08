"""What the tab shows, without a toolkit.
"""

import re
from capture.constants import SERVERS
from capture.setup import (MITMDUMP_VERSION_TIMEOUT_S, MITMPROXY_BROKEN,
                           MITMPROXY_MISSING, MITMPROXY_SLOW)
from game_data.characters import ATTRIBUTE_COLORS, CHARACTERS
from game_data.constants import PROVISIONAL_NAMES, item_names


# What Debug WS puts after each line the capture prints while handling a
# reply: how long each stage held it, in milliseconds.
#
#   server   the request going out, to its reply coming back
#   capture  the reply coming in, to the addon printing the line
#   pipe     the addon printing it, to the app reading it
#   UI       the app reading it, to the log showing it
#
# What none of them can see is the game sitting on an action before it
# sends the request -- so a line that is late with all four small was
# held by the game, which the program cannot shorten.
LAG_TAG = "lag"

# An Upgraded line's ceiling, in the Mythic colour, where it beats what
# the preset's combatant already wears in that slot.
MYTHIC_TAG = "value_mythic"
# What that colour means, under Upgrade Log Settings. The rule itself
# is `_beats_equipped` in the main window.
MYTHIC_NOTE = ("Purple max: higher than the Potential of the MF that "
               "preset's character wears in the same slot. Only for "
               "MFs +3 and up, and presets assigned to one character.")
# The Slot VI ATK% filter's words, one per row: the checkbox carries the
# first, and a label the second with the spinbox after it.
SLOT6_ATK_LABEL = "Don't show presets for Slot VI ATK%"
SLOT6_ATK_LABEL_2 = "with Shielding/Healing above:"

# The caption of the Capture Log's Ctrl+F box.
FIND_CAPTION = "Find:"
# The display option that trades each Potential range's ends for its
# likely middle -- `compute_fragment_potential_band`. The tip's first
# line is the maintainer's: an Upgraded line does not say which ends it
# shows, so it is easy to forget the option is on.
LIKELY_POTENTIAL_LABEL = "Show Potential's middle 80%"
LIKELY_POTENTIAL_TIP = (
    "IMPORTANT! Do not forget if you have this switched on!\n\n"
    "With this ON each Potential range shows 2/10 to 9/10 upgrade luck, "
    "removing the best and worst luck. This results in more realistic numbers")


def lag_text(stamp, shown):
    """The timing shown after a Debug WS line. See `LAG_TAG`."""
    def ms(since, until):
        return "%d" % round(1000 * (until - since))
    parts = []
    if stamp.get("sent") is not None:
        parts.append("server " + ms(stamp["sent"], stamp["got"]))
    parts.append("capture " + ms(stamp["got"], stamp["said"]))
    parts.append("pipe " + ms(stamp["said"], stamp["read"]))
    parts.append("UI " + ms(stamp["read"], shown))
    return "  (%s ms)" % ", ".join(parts)

# The prerequisite probe's mitmproxy line where it is not a plain OK, by
# `capture.check_mitmproxy`'s state. Slow is a warning and the capture
# may still start: mitmdump was found, and starts the same way, later.
MITMPROXY_LINES = {
    MITMPROXY_MISSING: "[X] mitmproxy not found!",
    MITMPROXY_BROKEN: "[X] mitmproxy not working",
    MITMPROXY_SLOW: (f"[!] mitmproxy did not answer in "
                     f"{MITMDUMP_VERSION_TIMEOUT_S} s: the computer may be "
                     f"busy, and a capture slow to start"),
}

# What the Region readout says before a capture has seen a connection.
REGION_UNKNOWN = "not detected yet"
# ...and when two games on different servers are running at once. The
# readout changes only when a capture stops, hence the second clause.
REGION_CONFLICT = "two servers at once -- close a game, capture again"

# At or below this, a fragment's ceiling is not worth reading and is
# drawn in warning yellow rather than green. A JUDGEMENT, not a
# threshold anything computes: 40 is where the maintainer stops
# caring, on a 0-100 Gear Score.
LOG_VALUE_POOR = 40

# One value in a `Highest ...` list: `21-80` or, where the fragment
# has no upgrades left, `80`. Anchored on the separator that starts
# every part, so the digits in a preset NAME are never matched.
LOG_VALUE_RE = re.compile(r"(?:: |, )(\d+)(?:-(\d+))?")

# The word that says what happened, and how to read it. `Created` is
# neither good nor bad -- a fragment arriving is news.
LOG_EVENT_TAGS = {
    "Upgraded": "event_good",
    "Deleted": "event_bad",
    "Created": "event_new",
}

# An item the tables cannot name, in a `Received ...` or `Spent ...`
# line: the addon writes its res_id where a name would go. Anchored on
# what FOLLOWS -- a space and a signed amount -- so an amount is never
# mistaken for an id and a name containing digits is never matched.
#
# **Marked so it can be filled in.** Every one of these is a row of
# `docs/items_id_unknown.tsv` that a capture has just put a name's
# worth of context beside; the colour is there to say which line to
# take to the dump.
LOG_UNKNOWN_ITEM_RE = re.compile(r"\b(\d{4,})(?= [+-]\d)")


def _provisional_item_re():
    """The names in a log line that may not stay their item's.

    Built from `PROVISIONAL_NAMES`, so the ids are recorded in one
    place -- beside the names themselves -- rather than spelled twice.
    Longest first, because one provisional name could be the opening of
    another and the first alternative to match is the one that wins.

    `None` where nothing is provisional, which is the state the set is
    working towards: every id in it leaves once a second event has
    confirmed its name.
    """
    names = sorted((item_names().get(rid) for rid in PROVISIONAL_NAMES),
                   key=lambda name: -len(name or ""))
    names = [re.escape(name) for name in names if name]
    if not names:
        return None
    return re.compile("(%s)" % "|".join(names))


# Names the program prints that may not be their item's for long. See
# `PROVISIONAL_NAMES`: an event currency the game could hand out again
# under a different name, drawn RED so a line carrying one is an
# invitation to check it rather than a reading to trust.
LOG_PROVISIONAL_ITEM_RE = _provisional_item_re()


NO_PRESETS = "No presets assigned yet."


def value_tag(value):
    """A value's tag: poor at or below `LOG_VALUE_POOR`, else good."""
    try:
        return "value_poor" if int(value) <= LOG_VALUE_POOR else "value_good"
    except ValueError:
        return "value_good"


def line_spans(msg):
    """(first, last, tag) for the parts of one log line that carry a
    verdict.

    Which event it was, and how good each number is -- neither of
    which the line's own tag can say, because a tag covers the whole
    insert. See `LOG_VALUE_POOR` for where the yellow starts.

    An item the tables cannot name is marked too, so a capture that
    hands over a new id says which one -- see `LOG_UNKNOWN_ITEM_RE`
    -- and so is one whose name is only provisional, which is the
    stronger warning of the two. See `LOG_PROVISIONAL_ITEM_RE`.

    Values are found by the SEPARATOR in front of them rather than
    by shape: every part of a `Highest ...` list begins with its
    number, right after `": "` or `", "`, so a digit inside a preset
    name is never mistaken for one. A preset named with `, 12` in it
    would still fool this; nothing else would.
    """
    out = []
    for word, tag in LOG_EVENT_TAGS.items():
        at = msg.find(word)
        if at >= 0:
            out.append((at, at + len(word), tag))
    for match in LOG_UNKNOWN_ITEM_RE.finditer(msg):
        out.append((match.start(1), match.end(1), "item_unknown"))
    if LOG_PROVISIONAL_ITEM_RE is not None:
        for match in LOG_PROVISIONAL_ITEM_RE.finditer(msg):
            out.append((match.start(1), match.end(1), "item_provisional"))
    head = msg.find("Highest ")
    if head < 0:
        return out
    found = list(LOG_VALUE_RE.finditer(msg, head))
    for index, m in enumerate(found):
        floor, ceiling = m.group(1), m.group(2)
        if ceiling is None:
            # One number: the fragment has no upgrades left, so this
            # IS the ceiling rather than a range's start.
            out.append((m.start(1), m.end(1), value_tag(floor)))
        else:
            out.append((m.start(1), m.end(1), "value_floor"))
            out.append((m.start(2), m.end(2), value_tag(ceiling)))
        # The rest of the part is the preset's name. It ends where
        # the NEXT part's separator begins rather than at the next
        # comma, so a name holding one keeps its colour.
        after = m.end() + 1
        until = (found[index + 1].start()
                 if index + 1 < len(found) else len(msg))
        if after < until:
            out.append((after, until, "preset_name"))
    return out


def beaten_spans(msg, beats):
    """(first, last) of each ceiling to draw in the Mythic colour: where
    it beats what the preset's combatant wears -- `_beats_equipped` in
    the main window decides which.

    An entry reads `low-high Name` or `high Name`, and ends at a
    comma or at the line's end, which is what keeps `Nine` from
    matching inside `Nine (Line of Justice)`. The number before the
    name is the ceiling either way.
    """
    out = []
    for name in beats or ():
        found = re.search(r"(\d+) %s(?=,|$)" % re.escape(name), msg)
        if found:
            out.append((found.start(1), found.end(1)))
    return out


def element_colour(res_ids):
    """The shared Element colour of a preset's combatants, or None.

    A preset assigned to combatants of one Element is drawn in that
    Element's colour; a preset spanning several stays on the default
    foreground, because there is no one colour that would be honest.
    Unknown combatants -- captured but not yet in CHARACTERS -- count
    as a distinct Element for this, so a preset covering one is never
    coloured on incomplete information.
    """
    elements = set()
    for rid in res_ids:
        # assignments_by_id is keyed by str(res_id) (the v2 schema);
        # CHARACTERS is keyed by int. Looking up the string finds
        # nothing and every preset silently reads as "unknown
        # Element", which looks exactly like "no shared Element".
        try:
            entry = CHARACTERS.get(int(rid))
        except (TypeError, ValueError):
            entry = None
        elements.add(entry.get("attribute") if entry else None)
        if len(elements) > 1:
            return None
    if len(elements) != 1:
        return None
    return ATTRIBUTE_COLORS.get(elements.pop())


def log_presets(assignments_by_id, has_preset, is_selected=None):
    """(name, its combatants' ids, colour, checked) per DISTINCT preset
    assigned to at least one combatant, by name. Checked where ANY of
    its combatants' flags is selected; every one without a
    `is_selected`."""
    preset_to_ids = {}
    for rid, preset in assignments_by_id.items():
        if preset and has_preset(preset):
            preset_to_ids.setdefault(preset, []).append(rid)
    return [(name, ids, element_colour(ids),
             any(is_selected(r) for r in ids)
             if is_selected is not None else True)
            for name, ids in sorted(preset_to_ids.items())]


def region_words(region_id):
    """What the Region readout says for `region_id`."""
    if region_id in (None, ""):
        return REGION_UNKNOWN
    if region_id == "conflict":
        return REGION_CONFLICT
    config = SERVERS.get(region_id)
    return config.display_name if config else str(region_id)
