"""What the Galactic Disaster tab shows, decided without a toolkit: which
pages are open and which finished, each count's words, and each
requirement's runs of words with their tags.
`ui/tabs/disaster_tab.py` draws them.

`disaster_challenges.board` reads the pages; this words them.
"""

import disaster_challenges

# What each line's `spacing1` comes from: a column's first line sits
# under the heading at the Checklist's heading gap, every line after it
# a requirement's pitch below the last. One tag per line, as on the
# Checklist: two tags setting one option resolve by priority, not sum.
FIRST_TAG = "first"
ROW_TAG = "requirement"
# A locked batch's line, and a tip's range, plus the row's id.
LOCKED_TAG = "locked"
TIP_PREFIX = "tip:"
# A requirement lit by the Event the player stands on, an Equipment name
# and a combatant name in its words, and a line of the button to pick
# for it. **Configured in this order**: a later tag's colour wins, so a
# lit row keeps its red, purple and green. An option line takes no
# pitch: it is the requirement's own next line, as its words' wrapped
# ones are.
LIT_TAG = "lit"
EQUIPMENT_TAG = "equipment"
COMBATANT_TAG = "combatant"
OPTION_TAG = "option"
# A button on another variant of the Unidentified Area than the one the
# player stands on, and the variant's name after a button's words.
AWAY_TAG = "away"
VARIANT_TAG = "variant"
# What opens an option's line, setting it off from the words above it,
# and what names the variant it is on after them.
OPTION_LINE = "> %s"
VARIANT_WORDS = " (%s)"

# The colours: a finished page's heading; a count with a reward waiting,
# steady on an open page and blinking on a finished one; a requirement
# the player's Event serves, an Equipment name, a combatant name, the
# button to pick.
FINISHED_COLOUR = "green"
UNCLAIMED_COLOUR = "orange"
LIT_COLOUR = "orange"
EQUIPMENT_COLOUR = "red"
COMBATANT_COLOUR = "purple"
OPTION_COLOUR = "green"


def split(board):
    """({page id: page}, the open pages' ids, the finished pages' ids),
    each in the game's order, of a `disaster_challenges.board`."""
    pages = {page.page: page for page in board.pages}
    open_pages = [page for page in disaster_challenges.PAGES
                  if page in pages
                  and not disaster_challenges.finished(pages[page])]
    done_pages = [page for page in disaster_challenges.PAGES
                  if page in pages
                  and disaster_challenges.finished(pages[page])]
    return pages, open_pages, done_pages


def count_words(page):
    """An open page's count, `done/total`."""
    return "%d/%d" % (page.done, page.total)


def count_colour(page):
    """An open page's count's colour: a reward waiting, or none."""
    return UNCLAIMED_COLOUR if page.unclaimed else "fg"


def finished_count(page):
    """A finished page's count in its two halves, the done figure and
    `/total`, set in two columns so every row's slash lines up."""
    return "%d" % page.done, "/%d" % page.total


def tip_tag(row):
    """The tag a requirement's tip is bound to."""
    return TIP_PREFIX + row.id


def tip_words(row):
    """A requirement's tip: the items still to find, a line each."""
    return "\n".join(row.tip)


def row_tags(row, index):
    """The tags a requirement's words take: its line's pitch, its tip's,
    and lit where the player's Event serves it."""
    tags = [FIRST_TAG if index == 0 else ROW_TAG]
    if row.tip:
        tags.append(tip_tag(row))
    if row.lit:
        tags.append(LIT_TAG)
    return tags


def option_runs(option):
    """[(words, tags)] for the line of one button to pick for a
    requirement: grey where it is on another variant than the player's,
    with that variant's name after it."""
    runs = [("\n" + OPTION_LINE % option.words,
             (AWAY_TAG if option.here is False else OPTION_TAG,))]
    if option.variant:
        runs.append((VARIANT_WORDS % option.variant, (VARIANT_TAG,)))
    return runs


def locked_runs(page):
    """[(words, tags)] for the page's locked batches, a line each after
    its requirements."""
    runs = []
    for index, words in enumerate(page.locked):
        first = not page.rows and index == 0
        runs.append((("" if first else "\n") + words,
                     (FIRST_TAG if first else ROW_TAG, LOCKED_TAG)))
    return runs
