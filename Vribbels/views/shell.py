"""What the main window shows around its tabs: which tabs, in what
order, under what titles, and the size it opens at.

The Qt shell builds its tab bar from `TABS`; the Tk shell names the
same tabs in `czn_optimizer_gui.setup_ui`. A key is the name the code
calls a tab by, which keeps upstream's words (`heroes` is the
Combatants tab: `CLAUDE.md`, *Naming*); the title is the game's.
"""

# (key, title), in the order the tab bar shows them.
TABS = (
    ("optimizer", "Optimizer"),
    ("inventory", "Memory Fragments"),
    ("readjust", "Substat Readjustment"),
    ("scoring", "Gear Score"),
    ("heroes", "Combatants"),
    ("materials", "Materials"),
    ("checklist", "Checklist"),
    ("disaster", "Galactic Disaster"),
    ("capture", "Capture"),
    ("setup", "Setup & Settings"),
    ("gacha", "Stats & Gacha History"),
    ("epione", "Epione"),
)
TITLES = dict(TABS)

# Each tab's group, by its title, and each group's colour, a key of the
# palette (`views.palette.COLORS`): a bar of that colour along the top
# of a tab finds it faster than reading the titles does. A tab not
# listed carries no bar. Green and yellow read alike, so they are never
# neighbours; red is the alert's. Tk draws the bars in
# `ui/utils/tab_bars.py`, Qt in `ui_qt/main_window.GroupTabBar`.
TAB_GROUPS = {
    "Optimizer": "gear",
    "Memory Fragments": "gear",
    "Gear Score": "gear",
    "Combatants": "gear",
    "Substat Readjustment": "gear",
    "Materials": "progress",
    "Checklist": "progress",
    "Galactic Disaster": "progress",
    "Capture": "app",
    "Setup & Settings": "app",
    "Stats & Gacha History": "stats",
    "Epione": "stats",
}
GROUP_COLOURS = {
    "gear": "accent",
    "progress": "green",
    "app": "purple",
    "stats": "yellow",
}

# The tab a launch opens on, and the one a first launch opens on
# instead: the proxy and certificate setup, without which nothing else
# has data.
FIRST_TAB = "optimizer"
FIRST_LAUNCH_TAB = "setup"

# The window a fresh launch opens, and the smallest it may be dragged
# to, at 100%. The Tk shell states these in device pixels and scales
# them by its UI scale (`ui.scaling.px`); the Qt shell in logical
# pixels, which Qt scales by the display's own scaling and the UI scale
# both. The default size is the design target; nothing has to look good
# at another, and nothing may break.
WINDOW_W, WINDOW_H = 1550, 1000
WINDOW_MIN_W, WINDOW_MIN_H = 1300, 800

WINDOW_TITLE = "Vribbels CZN Optimizer (Ikkoru)"
