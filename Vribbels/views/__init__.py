"""What each tab shows, decided without a toolkit.

A module here per tab: the rows, texts, orderings and tags a tab puts on
screen, as plain values. The tab under `ui/tabs/` imports it and keeps
only what a widget needs -- pixels, fonts, timers, colours by tag, and
the spacing markers.

Nothing here imports `tkinter`, a Qt binding or `ui`
(`checks/check_views_are_plain.py`), so the same module can feed either
toolkit's shell and a check can read a tab's values without a window.
"""
