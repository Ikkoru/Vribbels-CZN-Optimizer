"""The program's colours, by name: one dark palette.

Every Tk tab reads it through `context.colors`, and the Qt shell builds
its palette and style sheet from it (`ui_qt/theme.py`). A colour is
named for what it MEANS where that is one thing (`yellow_dim`, the floor
of a range), so the views layer can say which colour a value takes
without a toolkit.
"""

COLORS = {
    "bg": "#1e1e2e", "bg_light": "#2a2a3e", "bg_lighter": "#363650",
    # The strip the tabs sit in. Darker than `bg` by a hair, which is
    # enough to give the tab row a bottom EDGE across the full window --
    # without it the area right of the last tab is the same colour as
    # the content below, and the topmost element over there has nothing
    # above it to measure from.
    "bg_strip": "#191926",
    "fg": "#cdd6f4", "fg_dim": "#6c7086", "accent": "#89b4fa",
    "green": "#a6e3a1", "red": "#f38ba8", "yellow": "#f9e2af",
    "purple": "#cba6f7", "orange": "#FF8C00",
    # Selected rows and text, and hover on headings and scrollbars. Dark
    # enough that a row keeping its own colour when selected -- rarity,
    # a warning -- still reads on it.
    "select": "#091018",
    # `yellow` darkened at the same hue, for a value that is present but
    # is not the one to read -- the FLOOR of a potential range, against
    # the ceiling beside it. A second foreground rather than a second
    # weight because the Capture Log is one font throughout.
    "yellow_dim": "#d4a72c",
    # `accent` lightened, for a Capture Log event that is neither good
    # nor bad: a fragment arriving is news rather than a verdict.
    "blue_light": "#b8d4fd",
    # `green` and `red` at the same hue, a little darker and a little
    # stronger. For a verdict that answers for a BLOCK rather than for
    # a row -- a shop heading's total against the products beneath it
    # -- so the two read as the same yes and no without the heading's
    # answer being mistaken for one of theirs.
    "green_deep": "#8ee387", "red_deep": "#f76e94",
    # `red` a shade deeper again, and redder rather than pinker, for a
    # red countdown in its last 24 hours: the Checklist's headings stay
    # red for the last quarter of a period, which is days on a month
    # or a season, and the last day has to stand out of that.
    "red_last": "#f5617f",
    # The preset NAME in an Upgraded line. Off-white and warm, so it
    # reads as a label beside the coloured numbers rather than as one
    # more value to compare.
    "preset": "#d5d5c1",
}
