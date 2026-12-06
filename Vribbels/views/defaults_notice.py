"""The words of the notice saying what a launch changed in the user's
settings (`defaults_sync.report`): what moved, what was left though its
default moved, and where the files went before they changed.

Both shells' notices show `notice_text`; the dialog is each shell's
own (`ui/defaults_notice.py`, `ui_qt/notices.py`).
"""

TITLE = "Settings updated"

# Each kind of entry as the notice names it, in the order it lists them.
GROUP_WORDS = {
    "presets": "Gear Score presets",
    "reworked": "Gear Score presets, for the game's new substat rolls",
    "character_preset": "Combatant presets",
    "optimizer_settings": "Combatant settings",
    "settings": "Settings",
}

# An Optimizer setting as the Optimizer tab labels it.
FIELD_WORDS = {
    "optimize_for_level": "Optimize for LVL",
    "extra_pct": "Extra share",
    "dot_pct": "Agony share",
    "fracture_pct": "Fracture/Scorched share",
    "atk_def_split": "ATK/DEF split",
    "shielding_healing_weight": "Shielding & Healing",
    "force_main": "Force on a Slot",
    "have_at_least": "Have at least",
    "sets_selected": "Sets",
    "max_flex_slots": "Max Flex Slots",
    "set_effect_pcts": "set effect shares",
    "avg_card_dmg_pct": "average Card DMG",
    "avg_mult_buff_pct": "average buffs",
    "avg_add_buff_pct": "average buffs",
    "element_override": "Element override",
}

KEPT_HEADER = ("Left as they are, though their defaults changed (Restore "
               "Defaults offers the new ones):")

# The Setup & Settings switch, as its label reads on one line
# (`setup_tab.FOLLOW_TEXT`).
SWITCH_WORDS = "Update unchanged settings to new defaults automatically"

def _entries(entries):
    """{group: [what, ...]} in `GROUP_WORDS`' order, an Optimizer entry
    with the settings that moved after its name."""
    out = {}
    for entry in entries:
        what = str(entry.get("label"))
        fields = entry.get("fields")
        if fields:
            words = []
            for field in fields:
                word = FIELD_WORDS.get(field, field)
                if word not in words:
                    words.append(word)
            what = f"{what} ({', '.join(words)})"
        out.setdefault(entry.get("kind"), []).append(what)
    return {kind: out[kind] for kind in GROUP_WORDS if kind in out}


def notice_text(report, folder_word="settings"):
    """What `report` (`defaults_sync.report`) says, as the notice's
    lines: the backup first, where it is found if anything went wrong,
    then what was updated and what was left. "" where it says
    nothing."""
    if not report:
        return ""
    lines = []
    updated, kept = _entries(report.updated), _entries(report.kept)
    if updated:
        lines.append("Settings you never changed now have this version's "
                     "defaults.")
    if report.backup is not None:
        lines.append("Your files as they were: "
                     f"{folder_word}\\{report.backup.parent.name}\\"
                     f"{report.backup.name}")
    for header, groups in ((None, updated), (KEPT_HEADER, kept)):
        if not groups:
            continue
        if lines:
            lines.append("")
        if header:
            lines.append(header)
        lines += [f"{GROUP_WORDS[kind]}: {', '.join(names)}"
                  for kind, names in groups.items()]
    if updated:
        lines += ["", f"Setup & Settings turns this off: {SWITCH_WORDS}."]
    return "\n".join(lines)
