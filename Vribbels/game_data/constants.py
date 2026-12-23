"""
Game constants for CZN.

This module is the single source of truth for game-rule data that
doesn't live on individual characters / partners / fragments:

  - Experience -> level tables for characters and partners (CHARACTER_EXP_TABLE,
    PARTNER_EXP_TABLE) plus the get_level_from_exp / get_partner_level_from_exp
    helpers. Provenance is annotated at each table.

  - Affinity reward bonuses (FRIENDSHIP_BONUSES)
    and the closed-form get_friendship_bonus extrapolation. Each entry
    is the cumulative TOTAL (ATK, DEF, HP) at that level, NOT the
    increment.

  - Equipment slot definitions (EQUIPMENT_SLOTS / SLOT_ORDER) and rarity
    tables (RARITY, RARITY_COLORS, RARITY_BG_COLORS, RARITY_ICONS,
    RARITY_STARTING_SUBSTATS, UPGRADES_PER_RARITY).

  - CLASSES, the six combatant/partner classes. Both characters.py and
    partners.py use these strings; this is the only list of them.

  - Stat definitions (STATS dict) -- the central registry that maps the
    raw enum keys from the captured data to display names, percentage
    flags, and (for substat-eligible stats) per-roll min/max values.
    Main-stat-only stats (elemental DMG%) are marked with max_roll=0 as
    a sentinel; consumers iterating STATS for substat math skip these.

  - SLOT_MAIN_STATS for slot-eligible main stat names; MAX_LEVEL and
    UPGRADES_PER_RARITY for fragment-upgrade math.

  - GROWTH_STONES for the leveling-item registry used by the materials
    display (UI sugar; not part of stat math).

The game client's tables replace the contents of CHARACTER_EXP_TABLE,
PARTNER_EXP_TABLE, AFFINITY_TO_NEXT, FRIENDSHIP_BONUSES,
SLOT_MAIN_STATS and SUBSTAT_DRAW at launch, and STATS' roll bounds
(`client_overlay`); as typed here they are the fallback, and what
`docs/client_tables.py --audit` holds the client against. Where the
client's max rolls are not the ones the shipped presets were derived
with, the program re-works the presets (`preset_derivation.rework`).
MAIN_STAT_VALUES and MAX_LEVEL_PER_RARITY are held against the
client's on every run (`checks/check_client_overlay.py`) and never
replaced.


Note on capture-related constants
=================================
GAME_HOSTS, GAME_PORT, PROXY_PORT, OUTPUT_DIR and HOSTS_PATH live in
capture/constants.py: they are about the capture pipeline rather than
about the game's data.
"""

from typing import NamedTuple

# The six combatant/partner classes. Characters (characters.py) and
# partner cards (partners.py) both use these exact strings, and
# PARTNER_CLASS_STATS is keyed by (grade, class).
#
# ADD A NEWLY-RELEASED CLASS HERE. This is the only list of them, and
# the launch-time data check validates every character's and partner's
# `class` against it.
CLASSES = (
    "Controller",
    "Hunter",
    "Psionic",
    "Ranger",
    "Striker",
    "Vanguard",
)

# Experience thresholds for character levels (heroes).
#
# Each row is (cumulative_exp_required_to_reach_this_level, level).
# Levels are discrete in-game: a character with exp >= a checkpoint is at
# (at least) that level, until they accumulate enough for the next.
#
# Provenance (which checkpoints are firm vs. estimated):
#   confirmed:  every level 1–40 — from the in-game progression panel
#                (per-level exp deltas read off and summed into cumulative
#                totals; verified the level-40 total matches the prior
#                known value of 144000).
#               (154800, 41) through (295600, 49) — Amir, levels 41-49,
#                              read off snapshots over multiple sessions
#               (320000, 50) -- Amir at promotion 4/5, in-game level 50
#               (374900, 52) through (665900, 59) -- Amir, levels 52-59,
#                              read off snapshots over multiple sessions
#               (720000, 60) -- all max-level heroes in May 11 snapshot
#               (778200, 61) -- Amir, level 61 (confirmed checkpoint)
#   the client: (345900, 51) and (840500, 62), from its
#               `char_growth@char_exp`, which agrees with every level
#               above
#
# Every checkpoint below was read from the game. Do not interpolate
CHARACTER_EXP_TABLE = [
    (0, 1),       (100, 2),     (200, 3),     (400, 4),     (600, 5),
    (900, 6),     (1300, 7),    (1700, 8),    (2200, 9),    (2800, 10),
    (3400, 11),   (4100, 12),   (4900, 13),   (5700, 14),   (6600, 15),
    (7600, 16),   (8700, 17),   (9900, 18),   (11200, 19),  (12600, 20),
    (14100, 21),  (16200, 22),  (19000, 23),  (22400, 24),  (26400, 25),
    (31100, 26),  (36400, 27),  (42300, 28),  (48800, 29),  (56000, 30),
    (63900, 31),  (72000, 32),  (80300, 33),  (88800, 34),  (97500, 35),
    (106400, 36), (115500, 37), (124800, 38), (134300, 39), (144000, 40),
    (154800, 41), (167100, 42), (180900, 43), (196200, 44), (213000, 45),
    (231400, 46), (251300, 47), (272700, 48), (295600, 49), (320000, 50),
    (345900, 51), (374900, 52), (407100, 53), (442400, 54), (480800, 55),
    (522400, 56), (567100, 57), (614900, 58), (665900, 59), (720000, 60),
    (778200, 61), (840500, 62),
]

# Partner card exp table (separate progression from heroes).
# Confirmed grade-independent: a May 11 snapshot has 20 max-level partners
# across grades 4, 4.5, and 5 all at exactly exp=346,000.
#
# Provenance:
#   confirmed:  (100, 2)     — Douglas at promotion 0/5, in-game level 2
#               (1800, 10)   — Zatera at promotion 0/5, in-game level 10
#               (36300, 30)  — Raidel at promotion 2/5, in-game level 30
#               (346000, 60) — every max-level partner
#               levels 31-50 -- the promotion screen's per-level costs,
#                              summed from level 30; they land on 93500
#                              at 40 and 181000 at 50, both confirmed
#                              from captures
#   the client: every other level, from its `char_growth@char_exp`,
#               which agrees with every row above
PARTNER_EXP_TABLE = [
    (0, 1), (100, 2), (200, 3), (300, 4), (500, 5),
    (700, 6), (900, 7), (1200, 8), (1500, 9), (1800, 10),
    (2300, 11), (2800, 12), (3400, 13), (4000, 14), (4600, 15),
    (5200, 16), (5800, 17), (6600, 18), (7400, 19), (8200, 20),
    (9200, 21), (10600, 22), (12400, 23), (14600, 24), (17200, 25),
    (20300, 26), (23700, 27), (27500, 28), (31700, 29), (36300, 30),
    (41400, 31), (46700, 32), (52100, 33), (57600, 34), (63300, 35),
    (69100, 36), (75000, 37), (81000, 38), (87200, 39), (93500, 40),
    (100000, 41), (107000, 42), (114500, 43), (122500, 44), (131000, 45),
    (140000, 46), (149500, 47), (159500, 48), (170000, 49), (181000, 50),
    (193000, 51), (206000, 52), (220000, 53), (235000, 54), (251000, 55),
    (268000, 56), (286000, 57), (305000, 58), (325000, 59), (346000, 60),
]

# Affinity bonus rewards. The game calls this Affinity; the
# identifiers here say FRIENDSHIP, inherited from upstream. Keep
# user-visible text on the game's word.
#
# Each row is the CUMULATIVE TOTAL (level, ATK, DEF, HP) at that affection
# level — NOT an increment. The function below just looks up by level for
# values within the table and extrapolates for anything beyond it.
#
# In-game cycle (starting at level 2): +3 ATK -> +1 DEF -> +3 HP, repeat.
#   Level 2 +3 ATK -> totals (3, 0, 0)
#   Level 3 +1 DEF -> totals (3, 1, 0)
#   Level 4 +3 HP  -> totals (3, 1, 3)
#   Level 5 +3 ATK -> totals (6, 1, 3)
#   ... and so on.
FRIENDSHIP_BONUSES = [
    (1, 0, 0, 0),
    (2, 3, 0, 0), (3, 3, 1, 0), (4, 3, 1, 3),
    (5, 6, 1, 3), (6, 6, 2, 3), (7, 6, 2, 6),
    (8, 9, 2, 6), (9, 9, 3, 6), (10, 9, 3, 9),
    (11, 12, 3, 9), (12, 12, 4, 9), (13, 12, 4, 12),
    (14, 15, 4, 12), (15, 15, 5, 12), (16, 15, 5, 15),
    (17, 18, 5, 15), (18, 18, 6, 15), (19, 18, 6, 18),
    (20, 21, 6, 18), (21, 21, 7, 18), (22, 21, 7, 21),
    (23, 24, 7, 21), (24, 24, 8, 21), (25, 24, 8, 24),
    (26, 27, 8, 24), (27, 27, 9, 24), (28, 27, 9, 27),
    (29, 30, 9, 27), (30, 30, 10, 27), (31, 30, 10, 30),
    (32, 33, 10, 30), (33, 33, 11, 30), (34, 33, 11, 33),
    (35, 36, 11, 33), (36, 36, 12, 33), (37, 36, 12, 36),
    (38, 39, 12, 36), (39, 39, 13, 36), (40, 39, 13, 39),
]

# Capture-related constants (GAME_HOSTS, GAME_PORT, PROXY_PORT,
# OUTPUT_DIR, HOSTS_PATH) live in capture/constants.py, not here.

EQUIPMENT_SLOTS = {
    1: "I Shock",
    2: "II Suppression",
    3: "III Denial",
    4: "IV Ideal",
    5: "V Desire",
    6: "VI Imagination",
}

SLOT_ORDER = [1, 2, 3, 4, 5, 6]

# In-game rarity tiers, highest to lowest: Mythic, Legendary, Rare,
# Uncommon, Normal. Memory Fragments only ever come in the middle three
# -- Mythic and Normal exist in the game but not for MFs -- so the tiers
# tracked here stop at 4. Nearly every account uses Legendary MFs
# exclusively; they're easy to obtain.
RARITY = {1: "Normal", 2: "Uncommon", 3: "Rare", 4: "Legendary"}

# Legendary reads as gold in-game; orange is used here because it stays
# legible on the dark background.
#
# Mythic is here for the gacha's units, which no Memory Fragment ever
# is: a 5-star Combatant or Partner is Mythic, a 4-star Legendary and a
# 3-star Rare, so a unit's stars index this table directly. The purple
# is lighter than a pure violet, which would sink into the background
# where the blue and orange beside it stand out.
RARITY_COLORS = {
    1: "#888888",      # Normal - Gray
    2: "#50C878",      # Uncommon - Green
    3: "#00BFFF",      # Rare - Blue
    4: "#FF8C00",      # Legendary - Orange (gold in-game)
    5: "#B070FF",      # Mythic - Purple
}

RARITY_BG_COLORS = {
    1: "#1e1e2e",
    2: "#1e2e1e",      # Uncommon - Green tint
    3: "#1e2535",      # Rare - Blue tint
    4: "#2e2518",      # Legendary - Orange tint
}

RARITY_ICONS = {1: "[N]", 2: "[U]", 3: "[R]", 4: "[L]"}

RARITY_STARTING_SUBSTATS = {
    1: 0, 2: 1, 3: 2, 4: 3,
}

# Stat definitions with min/max roll values
#
# (display_name, short_name, is_percentage, max_roll, min_roll)
#
# A note on roll bounds:
#  - For substat-eligible stats, max_roll/min_roll are the actual per-roll
#    range as observed in-game.
#  - For MAIN-STAT-ONLY stats (the elemental DMG% block below), the values
#    are 0 / 0 as a sentinel meaning "this stat does not roll as a substat."
#    Every consumer that iterates STATS for substat-related work
#    (compute_gs_bounds, calculate_potential's candidate pool,
#    _raw_substat_score) skips entries whose max_roll <= 0, so these can
#    coexist in the dict without polluting GS calculations.
#  - The elemental DMG% values are determined by the fragment's level
#    instead of rolling: starts at +5%, gains a flat +2.2% per Legendary
#    level-up. The optimizer reads the resulting value straight from the
#    captured data; it does not need to compute it.
STATS = {
    "S_ATK_INC_ADD_OUT": ("Flat ATK", "Flat ATK", False, 8.0, 5.0),
    "S_ATK_INC_RATE_OUT": ("ATK%", "ATK%", True, 1.3, 0.8),
    "S_ADDI_ATK_DMG_RATE_INC_ADD": ("Extra DMG%", "Extra DMG%", True, 3.4, 2.7),
    "S_DEF_INC_ADD_OUT": ("Flat DEF", "Flat DEF", False, 5.0, 3.0),
    "S_DEF_INC_RATE_OUT": ("DEF%", "DEF%", True, 1.3, 0.8),
    "S_HP_INC_ADD_OUT": ("Flat HP", "Flat HP", False, 12.0, 10.0),
    "S_HP_INC_RATE_OUT": ("HP%", "HP%", True, 1.3, 0.8),
    "S_CRI_INC_ADD": ("CRate", "CRate", True, 2.0, 1.2),
    "S_CRI_DMG_RATE_INC_ADD": ("CDmg", "CDmg", True, 4.0, 2.4),
    "S_CHARGING_POWER_INC_ADD": ("Ego", "Ego", False, 5.0, 2.0),
    "S_DOT_ATK_DMG_RATE_INC_ADD": ("DoT%", "DoT%", True, 3.4, 2.7),
    # ---- Main-stat-only (slot 5). Not rollable; 0/0 is the sentinel. ----
    "S_RED_DMG_RATE_INC_ADD":    ("Passion DMG%",  "Passion",  True, 0, 0),
    "S_GREEN_DMG_RATE_INC_ADD":  ("Order DMG%",    "Order",    True, 0, 0),
    "S_BLUE_DMG_RATE_INC_ADD":   ("Justice DMG%",  "Justice",  True, 0, 0),
    "S_PURPLE_DMG_RATE_INC_ADD": ("Void DMG%",     "Void",     True, 0, 0),
    "S_ORANGE_DMG_RATE_INC_ADD": ("Instinct DMG%", "Instinct", True, 0, 0),
}

# How often each substat is drawn as a NEW one, against the others: an
# added substat is each stat the fragment can still gain in proportion
# to its weight among them (`docs/game_formulas.md` §2). The game
# client's `piece_option.ratio`, which replaces these at launch
# (`client_overlay`); typed here, they are the fallback.
SUBSTAT_DRAW = {
    "S_ATK_INC_ADD_OUT": 100, "S_DEF_INC_ADD_OUT": 100,
    "S_HP_INC_ADD_OUT": 100,
    "S_ATK_INC_RATE_OUT": 90, "S_DEF_INC_RATE_OUT": 90,
    "S_HP_INC_RATE_OUT": 90,
    "S_ADDI_ATK_DMG_RATE_INC_ADD": 80, "S_DOT_ATK_DMG_RATE_INC_ADD": 80,
    "S_CRI_INC_ADD": 70, "S_CRI_DMG_RATE_INC_ADD": 70,
    "S_CHARGING_POWER_INC_ADD": 70,
}

STAT_SHORT_NAMES = {info[0]: info[1] for info in STATS.values()}
ALL_STAT_NAMES = [s[0] for s in STATS.values()]


# ============================================================================
# Display-name overrides
# ============================================================================
#
# Maps an internal STATS .name (the canonical key used in captured-data
# dicts, set definitions, calculate_build_stats, preset weights, etc.)
# to its user-facing label.
#
# Code that's READING captured data or LOOKING UP in stat dicts continues
# to use the internal key. Code that DISPLAYS a stat name to the user
# should translate through this mapping:
#
#     label = DISPLAY_NAMES.get(stat_key, stat_key)
#
# (The .get() with the key as default makes it safe for stats not in this
# table -- they'll display their internal name unchanged.)
#
# Why this layer instead of renaming STATS directly? Renaming STATS keys
# would cascade through every saved scoring preset, every optimizer
# settings entry, and every set-effect definition; this lookup layer lets
# the rename land in the UI immediately while the data model stays
# backward-compatible. A future change could promote these to the canonical
# names everywhere (with a migration step in PresetManager / OptimizerSettings
# .load to translate old keys to new) -- this dict is the migration map
# when that day comes.
#
# Not every tab translates: grep for DISPLAY_NAMES to see which do.
# A tab that doesn't shows the internal key instead, which is a display
# inconsistency rather than a fault.
DISPLAY_NAMES = {
    "Flat ATK":      "ATK Flat",
    "Flat DEF":      "DEF Flat",
    "Flat HP":       "HP Flat",
    "CRate":         "Crit%",
    "CDmg":          "CDMG%",
    "Extra DMG%":    "Extra%",
    "Passion DMG%":  "Passion%",
    "Order DMG%":    "Order%",
    "Justice DMG%":  "Justice%",
    "Void DMG%":     "Void%",
    "Instinct DMG%": "Instinct%",
}

# Which main stats each slot can carry, in the game's order. The game
# client's options replace these at launch (`client_overlay`); typed
# here, they are the fallback.
SLOT_MAIN_STATS = {
    1: ["Flat ATK"],
    2: ["Flat DEF"],
    3: ["Flat HP"],
    4: ["ATK%", "HP%", "CRate", "CDmg"],
    5: ["ATK%", "HP%", "Passion DMG%", "Order DMG%", "Justice DMG%", "Void DMG%", "Instinct DMG%"],
    6: ["ATK%", "DEF%", "HP%", "Ego"],
}

# Maximum main stat values per (slot, stat_name) at Legendary max level.
#
# Read off in-game; documents what `fragment.main_stat.value` should
# converge to for a maxed Legendary fragment. The optimizer doesn't read
# this directly -- it uses fragment.main_stat.value from captured data --
# but the table is useful for:
#   - Sanity-checking captured values
#   - Future UI affordances (e.g. "this fragment's main stat is at X% of
#     its ceiling")
MAIN_STAT_VALUES = {
    (1, "Flat ATK"):       22,
    (2, "Flat DEF"):       22,
    (3, "Flat HP"):        37,
    (4, "ATK%"):           25,
    (4, "HP%"):            25,
    (4, "CRate"):          27,
    (4, "CDmg"):           40.8,
    (5, "ATK%"):           25,
    (5, "HP%"):            25,
    (5, "Passion DMG%"):   16,
    (5, "Order DMG%"):     16,
    (5, "Justice DMG%"):   16,
    (5, "Void DMG%"):      16,
    (5, "Instinct DMG%"):  16,
    (6, "ATK%"):           25,
    (6, "DEF%"):           25,
    (6, "HP%"):            25,
    (6, "Ego"):            40,
}

# MAX_LEVEL is LEGENDARY's cap. The cap is rarity-dependent: Legendary 5,
# Rare 4, Uncommon 3 -- each rarity starts with one fewer substat and
# gets one fewer level-up, so every rarity converges on 4 substats at max
# level. See MAX_LEVEL_PER_RARITY and docs/game_formulas.md §2.
MAX_LEVEL = 5
MAX_LEVEL_PER_RARITY = {2: 3, 3: 4, 4: 5}
# Level-ups that roll into an EXISTING substat, i.e. the level-ups left
# after the fragment has gained its fourth substat:
#   max_level - (4 - starting_substats)
# Only `max(values())` is consumed now (as the GS bounds anchor in
# models/memory_fragment.py); remaining-upgrade counts come from
# MAX_LEVEL_PER_RARITY minus the fragment's level instead, which is exact.
UPGRADES_PER_RARITY = {2: 0, 3: 2, 4: 4}

# Growth Stone items - maps res_id to (attribute, quality, icon_filename)
GROWTH_STONES = {
    # Passion stones
    3120001: ("Passion", "Common", "icon_item_card_levelup_love_1.png"),
    3120002: ("Passion", "Great", "icon_item_card_levelup_love_2.png"),
    3120003: ("Passion", "Premium", "icon_item_card_levelup_love_3.png"),
    # Instinct stones
    3120011: ("Instinct", "Common", "icon_item_card_levelup_instinct_1.png"),
    3120012: ("Instinct", "Great", "icon_item_card_levelup_instinct_2.png"),
    3120013: ("Instinct", "Premium", "icon_item_card_levelup_instinct_3.png"),
    # Void stones
    3120021: ("Void", "Common", "icon_item_card_levelup_creed_1.png"),
    3120022: ("Void", "Great", "icon_item_card_levelup_creed_2.png"),
    3120023: ("Void", "Premium", "icon_item_card_levelup_creed_3.png"),
    # Order stones
    3120031: ("Order", "Common", "icon_item_card_levelup_norms_1.png"),
    3120032: ("Order", "Great", "icon_item_card_levelup_norms_2.png"),
    3120033: ("Order", "Premium", "icon_item_card_levelup_norms_3.png"),
    # Justice stones
    3120051: ("Justice", "Common", "icon_item_card_levelup_narcissism_1.png"),
    3120052: ("Justice", "Great", "icon_item_card_levelup_narcissism_2.png"),
    3120053: ("Justice", "Premium", "icon_item_card_levelup_narcissism_3.png"),
}

# The tables below name the same shape as GROWTH_STONES: a res_id, what
# distinguishes it inside its family, and the icon file that draws it.
#
# **A res_id's own digits carry the family, the group and the tier**, as
# `FFFF0GT` -- so `3130043` is family 313 (Combatant promotion), group 4
# and tier 3. The group is the CLASS in the promotion families where it
# is the Element in the stones above, which is why those have six groups
# and the stones five.
#
# The icon names are the game's own. Two classes are spelled differently
# there than in game: `defender` draws Vanguard and `psionics` draws
# Psionic. Nothing in the assets says so -- what settles it is the class
# digit against the six class names in `characters.py`, plus in-game
# counts read against the ids.

# Combatant promotion materials - res_id to (class, tier, icon_filename).
COMBATANT_PROMOTION = {
    # Striker
    3130001: ("Striker", "Common", "icon_item_char_ascend_striker_1.png"),
    3130002: ("Striker", "Advanced", "icon_item_char_ascend_striker_2.png"),
    3130003: ("Striker", "Premium", "icon_item_char_ascend_striker_3.png"),
    # Vanguard
    3130011: ("Vanguard", "Common", "icon_item_char_ascend_defender_1.png"),
    3130012: ("Vanguard", "Advanced", "icon_item_char_ascend_defender_2.png"),
    3130013: ("Vanguard", "Premium", "icon_item_char_ascend_defender_3.png"),
    # Hunter
    3130021: ("Hunter", "Common", "icon_item_char_ascend_hunter_1.png"),
    3130022: ("Hunter", "Advanced", "icon_item_char_ascend_hunter_2.png"),
    3130023: ("Hunter", "Premium", "icon_item_char_ascend_hunter_3.png"),
    # Ranger
    3130031: ("Ranger", "Common", "icon_item_char_ascend_ranger_1.png"),
    3130032: ("Ranger", "Advanced", "icon_item_char_ascend_ranger_2.png"),
    3130033: ("Ranger", "Premium", "icon_item_char_ascend_ranger_3.png"),
    # Psionic
    3130041: ("Psionic", "Common", "icon_item_char_ascend_psionics_1.png"),
    3130042: ("Psionic", "Advanced", "icon_item_char_ascend_psionics_2.png"),
    3130043: ("Psionic", "Premium", "icon_item_char_ascend_psionics_3.png"),
    # Controller
    3130051: ("Controller", "Common", "icon_item_char_ascend_controller_1.png"),
    3130052: ("Controller", "Advanced", "icon_item_char_ascend_controller_2.png"),
    3130053: ("Controller", "Premium", "icon_item_char_ascend_controller_3.png"),
}

# Partner promotion materials - res_id to (class, tier, icon_filename).
PARTNER_PROMOTION = {
    # Striker
    3140001: ("Striker", "Common", "icon_item_supporter_classup_striker_1.png"),
    3140002: ("Striker", "Advanced", "icon_item_supporter_classup_striker_2.png"),
    3140003: ("Striker", "Premium", "icon_item_supporter_classup_striker_3.png"),
    # Vanguard
    3140011: ("Vanguard", "Common", "icon_item_supporter_classup_defender_1.png"),
    3140012: ("Vanguard", "Advanced", "icon_item_supporter_classup_defender_2.png"),
    3140013: ("Vanguard", "Premium", "icon_item_supporter_classup_defender_3.png"),
    # Hunter
    3140021: ("Hunter", "Common", "icon_item_supporter_classup_hunter_1.png"),
    3140022: ("Hunter", "Advanced", "icon_item_supporter_classup_hunter_2.png"),
    3140023: ("Hunter", "Premium", "icon_item_supporter_classup_hunter_3.png"),
    # Ranger
    3140031: ("Ranger", "Common", "icon_item_supporter_classup_ranger_1.png"),
    3140032: ("Ranger", "Advanced", "icon_item_supporter_classup_ranger_2.png"),
    3140033: ("Ranger", "Premium", "icon_item_supporter_classup_ranger_3.png"),
    # Psionic
    3140041: ("Psionic", "Common", "icon_item_supporter_classup_psionics_1.png"),
    3140042: ("Psionic", "Advanced", "icon_item_supporter_classup_psionics_2.png"),
    3140043: ("Psionic", "Premium", "icon_item_supporter_classup_psionics_3.png"),
    # Controller
    3140051: ("Controller", "Common", "icon_item_supporter_classup_controller_1.png"),
    3140052: ("Controller", "Advanced", "icon_item_supporter_classup_controller_2.png"),
    3140053: ("Controller", "Premium", "icon_item_supporter_classup_controller_3.png"),
}

# Levelling materials - res_id to (what it levels, tier, icon_filename).
EXP_MATERIALS = {
    # Battle Memory, for Combatants
    3100001: ("Combatant", "Basic", "icon_item_char_level_materal_1.png"),
    3100002: ("Combatant", "Advanced", "icon_item_char_level_materal_2.png"),
    3100003: ("Combatant", "Premium", "icon_item_char_level_materal_3.png"),
    # Support Data, for Partners
    3100021: ("Partner", "Basic", "icon_item_supporter_level_materal_1.png"),
    3100022: ("Partner", "Advanced", "icon_item_supporter_level_materal_2.png"),
    3100023: ("Partner", "Premium", "icon_item_supporter_level_materal_3.png"),
}

# Everything else identified so far - res_id to (name, icon_filename).
# These have no group and no tier: each is one item, and the first
# three are held as CURRENCIES rather than in the item list.
NAMED_MATERIALS = {
    2000001: ("Unit", "currency_unit.png"),
    2100001: ("Universal Tactical Certificate", "currency_combatant_ascend_public.png"), # Equivalent to Common Manual of any class (Combatant Promotion material)
    2100002: ("Universal Support Certificate", "currency_supporter_ascend_public.png"),  # Equivalent to Common Certificate of any class (Partner Promotion material)
    2100003: ("Potential Disk", "currency_ego_tree_public.png"),                         # Equivalent to Common Growth Stone of any Element (Potential leveling material)
    2000027: ("Loot Certification Card", "currency_chaos_week_reward.png"), # Used to exchange for Chaos run rewards. Max 4 stored, so the weekly grant of 4 reads as a reset to 4. A SOFT cap: 60 Aether buys one, uncapped
    2000036: ("Reason", "currency_chaos_assault_stamina.png"),              # Used to exchange for Sortie run rewards. Max 9 stored, 3 granted every Sunday 18:00 UTC. A SOFT cap: 60 Aether buys one, uncapped
    3000003: ("Undetermined Ego Crystal", "icon_item_card_levelup_all_1.png"), # Used for the final level of specific Potential Nodes
    3110001: ("Eye of Wailing Prodigal", "icon_item_akcalion_3.png"),          # Used for the final several levels of specific Potential Nodes
    3110004: ("Shards of Condemnation", "currency_chaos.png"),                 # Used for the final several levels of specific Potential Nodes
    # The gacha currencies. None has a tier or a NAME_RARITY entry to
    # derive a rarity from, so each row states it: Mythic, the game
    # client's `RARITY_UNIQUE`.
    2000004: ("Crystals", "currency_paid_crystal.png", "Mythic"),                                     # 160 to a pull
    2000010: ("Signal Amplification Anchor", "currency_gacha_ticket_rateup_supporter.png", "Mythic"), # one pull each; turns into the next one for one
    2000058: ("Shortwave Capture Anchor", "currency_gacha_ticket_pickup_partner.png", "Mythic"),      # one pull each, Partner Rate-Up banners only
}

# Ids the program can NAME and does nothing else with. Not an item
# table: there is no art for them and no rarity anyone has established,
# so `item_art` must not answer for them -- a rarity it cannot price
# costs a whole family its plates, which `check_item_art` is there to
# catch.
#
# **This is where an identification survives.** The dumps are the place
# one is worked out and `docs/items_id_known_not_in_materials.tsv` is the
# worklist, but where no client read and no shipped table names an id,
# its name reaches the running program only from here -- which is what
# lets a Capture Log line say `Traces of Memory +40` rather than
# `3210001 +40`. The client's name goes over one here (`item_names`).
#
# Kept in step with that TSV by hand. `docs/items_id_dump.py` reads the
# keys to keep these ids ON the worklist rather than promoting them:
# knowing what an id IS is not the same as the program using it.
#
# Two Aether facts worth keeping: a x6 stage entry debited exactly 100
# and left 55 of the 155 the account had, and `add_max` on its record
# is 80, which is the natural cap rather than the ceiling. The other
# recovery item, `Aether Bean Powder`, has no res_id yet -- the account
# holds none, so no capture carries it.
RECORDED_NAMES = {
    2000002: "Aether",
    2000007: "Clockwork of Time",
    2000011: "Moment of the Radiant Hero",
    2000012: "Moment of the Radiant Traveler",
    2000014: "Tear of God",
    2000016: "Rescue Anchor",
    2000018: "Research Notes",
    2000020: "Zeronium",
    2000022: "Special Security Code",
    2000023: "Prism Lens",
    2000024: "Prism Film",
    2000031: "Policy Point",
    2000032: "Crystal of Discord",
    2000048: "Command Delegation Module",
    3000005: "Chaos Orb",
    3000008: "Tactical Data",
    3000009: "Memory of Light",
    3200001: "Particles of Memory",
    3200002: "Core of Memory",
    3210001: "Traces of Memory",
    3210002: "Multidimensional Alignment Material",
    3300001: "Sweet Choconilla",
    3300002: "Exquisite Slice of Cake",
    3300003: "Wing Step A-50",
    3300004: "Mysterious Encyclopedia",
    3300005: "Perfect Spray Gun",
    3300006: "Locket Necklace of Memories",
    3300007: "Excellent Merit Badge",
    3300008: "Lucky Sachet",
    3300011: "Carefully Handwritten Letter",
    3300009: "Hidden Card",
    3300010: "Strange Decoration",
    3300012: "Heartbeat Perfume",
    3300013: "Cute Rabbit Doll",
    3300014: "Nightmare-Repelling Dreamcatcher",
    3300015: "Legendary Combat Manual",
    3300016: "Handmade Wooden Doll",
    3300018: "A Not So Boring Wait",
    3300019: "Midsummer Night Fireworks",
    3300017: "Heartfelt Guitar Pick",
    3300020: "Limited Edition Teddy Bear",
    3310005: "B-Grade Policy Report",
    3310006: "A-Grade Policy Report",
    3310007: "Special Grade Policy Report",
    3920007: "Black Mass",
    3920013: "Core of the Reverse",
    3920014: "Core of Annihilation",
    3920015: "Colorless Core",
    3920022: "Abyssal Core",
    3920023: "Core of Archetype",
    3920024: "Core of Potential",
    3920029: "Core of Variables",
    3920030: "Core of Phase",
    3920031: "Enrapturing Crystal",
    3930003: "Core of Resonance",
    3930004: "Core of Mutation",
    # Paid once, for finishing a summer event's last puzzle: the 2026
    # summer event's Olga illustration.
    4010003: "Summer Event Illustration Item (3rd)",
    4020001: "Midsummer Night Memories",
    # One per combatant, each unlocking its animated card;
    # `purchase_card_animation` names the rest.
    5201028: "Prism Module - Maribell",
    5201083: "Prism Module - Olga",
    5110001: "Omega Code",
    5210000: "Prism Module - Nominate",
    5210001: "Prism Module - Masterpiece",
    # Season 4's: a save-data background and a Galactic Medal sharing
    # the season's name, and a medal and a sticker.
    9210049: "Shattered Light and Claw",
    9210051: "Memories of the Beach Café Festival",
    9300254: "Shattered Light and Claw",
    9300259: "Glorious Allegory",
    9300261: "Perfect Taxidermy",
    9300271: "Petite Anis",
    # Stickers, named by the maintainer in the item worklist.
    9300122: "Forbidden Catalyst Yuki",
    9300291: "Full-Scale Offensive Sticker",
    9400008: "Forbidden Catalyst Chizuru",
    # Animated card unlocks, which the game names after what they
    # unlock rather than after themselves. The last two share a name:
    # the collaboration issued two separate items under it.
    9400080: "Arky",
    9400081: "Kayron",
    9400082: "Witch of the Mere Tenebria",
    9400083: "CZN x Epic Seven",
    9400104: "CZN x Epic Seven",
    9400107: "Rabbit Veronica",
    9400108: "Sereniel's Vacation",
    # `event_bartender_1`'s final reward, the pair that unlocks only
    # once every other reward has been taken.
    9700001: "The Last of Summer in a Glass",
    9700002: "Waves Underneath the Stars",
}



RECORDED_ONLY = frozenset(RECORDED_NAMES)

# Ids whose name may not be the item's for long -- an event currency
# the game might hand out again under another name, or a placeholder
# standing in for one. The Capture Log draws these RED, so a line
# naming one is an invitation to check it against the game rather than
# a reading to trust.
#
# A name here is provisional, not wrong: the program uses it exactly
# like any other. What the colour asks is whether a LATER event is
# paying the same id something else -- which is the one way a
# hand-recorded name goes quietly stale.
#
# `docs/items_id_known_not_in_materials.tsv` carries the reason beside
# each, and an id leaves this set when a second event has confirmed it.
PROVISIONAL_NAMES = frozenset({
    4020001,   # "Midsummer Night Memories" -- one summer's name on an
               # id that looks like a general event-item slot
})


# How the game writes an Element after "Growth Stone of", where it is
# not the Element's bare name.
STONE_ELEMENT_WORDS = {"Void": "the Void"}


def growth_stone_name(element, tier):
    """A growth stone's name, as the game spells it: `Great Growth Stone
    of Passion`, `Great Growth Stone of the Void`."""
    return f"{tier} Growth Stone of {STONE_ELEMENT_WORDS.get(element, element)}"


def item_names():
    """{res_id: display name} for every item this build can name.

    **The game client's names go over the program's own**
    (`game_client.known_item_names`). A patch can give an id another
    item -- one the client called `Pharanes [Master 4]` came back as a
    sticker -- and a name kept here would then go on naming the old
    one. The program's names (`hand_item_names`) stand where no client
    read and no shipped table names an item. Where the two disagree,
    `python docs/client_tables.py --audit` says so.
    """
    import game_client
    names = hand_item_names()
    names.update(game_client.known_item_names())
    return names


def hand_item_names():
    """{res_id: display name} for every item the program's own tables
    name, the client's names left out: what `item_names` falls back on,
    and what `--audit` holds against the client.

    **A shaped row's name is BUILT from its fields**, and each family
    spells it a different way round -- `Great Growth Stone of Passion`
    against `Advanced Battle Memory`. A caller reading `row[0]` gets
    the GROUP (`Combatant`, `Passion`) rather than a name, which is the
    trap this exists to close.

    `RECORDED_NAMES` goes on last, so an identification made by hand
    wins over anything derived.
    """
    names = {rid: row[0] for rid, row in NAMED_MATERIALS.items()}
    names.update({rid: row[0] for rid, row in PERIOD_ITEMS.items()})
    names.update({rid: growth_stone_name(row[0], row[1])
                  for rid, row in GROWTH_STONES.items()})
    names.update({rid: f"{row[1]} {row[0]} Manual"
                  for rid, row in COMBATANT_PROMOTION.items()})
    names.update({rid: f"{row[1]} {row[0]} Certificate"
                  for rid, row in PARTNER_PROMOTION.items()})
    names.update({rid: "%s %s" % (row[1], "Battle Memory"
                                  if row[0] == "Combatant" else "Support Data")
                  for rid, row in EXP_MATERIALS.items()})
    names.update(RECORDED_NAMES)
    return names

#
# Items held with an EXPIRY rather than as a count - res_id to
# (name, icon_filename).
#
# These live in `inventory.period_items`, not in the item list, and are
# nested one level deeper than everything else: the entry is the ITEM
# and its `value` lists the COPIES, each with its own `end_time` and a
# `count` of the items it stands for. So the number held is those
# counts added up, and there is no `amount` anywhere to read it from.
# `period_items.held` is what knows the shape.
#
# Only the items given an icon are here. Every item the game deletes
# after a while is in the client's `item_period` table
# (`game_client.known_period_items`).
PERIOD_ITEMS = {
    3920026: ("Time-Limited Command Delegation Module - 14 Days",
              "currency_chaos_delegation_module.png"),  # Used to speed up Chaos runs. Expire 14 days after acquisition.
}

# The `Great Rift Weekly Score` is `disaster_boss_rank_entities` up to
# season 4 and `disaster_boss_reward_entities` from season 5, which the
# capture keeps and the Checklist's Seasonal Accumulated Score row
# reads. Up to season 4 one payload carries the figure under two paths:
#
#   .../disaster_s04_rank_01/week_total_score
#   .../disaster_s04_rank_01/best_score
#
# `week_total_score` is the one the name matches; `best_score` sharing
# its value is what a first week looks like, not evidence they are the
# same field.

# The Communication Pass -- `currency_town_visit.png`, used for
# Counseling and Excursions -- IS NEVER DEBITED. The client gives it an
# item, 2000006 (`currency_define`'s `town_visit_ticket`), whose
# balance sits where the account started it however many are spent: a
# debug capture taken while one was spent shows the `town / run_visit`
# reply carrying what the visit GAVE and debiting nothing, with no
# negative `diff` anywhere and no id moving between the captures either
# side of it.
#
# **The count is DERIVED, not stored.** It is the day's allowance less
# what has been spent today:
#
#   excursions.daily_passes
#     - characters.town_data.day_changeable_data.use_town_visit_count
#
# The allowance is per account: the client's `town_visit_ticket_max`,
# 3, and one more for each of the two town research nodes whose effect
# is `VISIT_TICKET_MAX__NUM` ("Increase the maximum amount of
# Communications Passes you can have"), at the levels the snapshot's
# `town_research_level_map` holds.
#
# Read against two readings off the screen, on an account holding both
# nodes: 0 spent showed 5 passes and 1 spent showed 4. The counter
# agrees with the `town_visit_info`
# board's own visited flags in every snapshot, and
# `town_visit_reset_time` beside it is when it goes back to 0 -- 18:00
# UTC, which is when the game says the allowance is granted.

# Every ARCHIVE GIFT item is named. What they are is settled --
# `characters.archive_gift_data` is keyed by combatant and lists
# these ids in its `item_id_list`, with
# `reward_received_item_id_list` saying which have been handed over
# -- and the NAMES, which no payload spells, are all in
# RECORDED_NAMES above.


# Item rarity, rarest last, mapped to the plate that draws it. Two of
# the five are spelled differently by the assets than by the game --
# `legend` draws Legendary and `unique` draws Mythic -- which is why
# the tables carry the game's word and this turns it into a filename.
#
# NOT the same vocabulary as RARITY_COLORS further up: that is Memory
# Fragments, four grades starting at Normal, against five here.
RARITY_PLATES = {
    "Common": "common",
    "Uncommon": "uncommon",
    "Rare": "rare",
    "Legendary": "legend",
    "Mythic": "unique",
}

# What a TIER word is worth as a rarity. Every shaped table states a
# tier in its second field, so a stone, a manual and a battle memory of
# the same tier plate alike and none of those rows has to say so.
#
# Uncommon is absent deliberately: no item in these tables is one.
TIER_RARITY = {
    "Common": "Common",
    "Basic": "Common",
    "Great": "Rare",
    "Advanced": "Rare",
    "Premium": "Legendary",
}

# The items with no tier for the table above to read, by name.
NAME_RARITY = {
    "Unit": "Common",
    "Universal Tactical Certificate": "Legendary",
    "Universal Support Certificate": "Legendary",
    "Potential Disk": "Legendary",
    "Loot Certification Card": "Legendary",
    "Reason": "Legendary",
    "Eye of Wailing Prodigal": "Legendary",
    "Shards of Condemnation": "Legendary",
    "Undetermined Ego Crystal": "Mythic",
    "Time-Limited Command Delegation Module - 14 Days": "Mythic",
}


# Every table above, in the order a lookup should try them. They
# differ in what their second field means -- an Element, a class, what
# a material levels, or nothing at all -- so a caller wanting only the
# art goes through `item_art` rather than unpacking a row itself.
ITEM_TABLES = (GROWTH_STONES, COMBATANT_PROMOTION, PARTNER_PROMOTION,
               EXP_MATERIALS, NAMED_MATERIALS, PERIOD_ITEMS)


def rarity_plate(rarity):
    """The plate filename for a rarity word, or "" if none names one.

    Two of the five words are spelled differently by the assets than by
    the game, which `RARITY_PLATES` is what holds -- so a caller that
    has a rarity and wants a file comes through here rather than
    building the name itself.
    """
    word = RARITY_PLATES.get(rarity)
    return f"bg_item_rarity_{word}.png" if word else ""


class ItemArt(NamedTuple):
    """What draws one item: its icon, and the plate behind it.

    `rarity` is the game's word, which `RARITY_PLATES` turns into a
    filename. "" where nothing names one.
    """
    icon: str
    rarity: str = ""

    @property
    def plate(self):
        """The plate's filename, or "" for an item with no rarity."""
        return rarity_plate(self.rarity)


def item_art(res_id):
    """The art for an id from any of the item tables, or None.

    The icon is the first field naming a `.png`; what comes before it
    says what the item is, and what comes after it -- if anything --
    states a rarity outright.

    **An icon of `""` is an item with no art yet**, and the caller
    draws its plate alone. That is not the same as an id no table
    names, which is None -- one is known and undrawn, the other is not
    known at all, and a tile in the first case still carries a count.

    **The game client's rarity wins** wherever it rates the id
    (`game_client.known_item_rarities`); the tables' own, `table_art`,
    is the fallback.
    """
    import game_client
    art = table_art(res_id)
    rarity = game_client.known_item_rarities().get(res_id)
    return art._replace(rarity=rarity) if art and rarity else art


def table_art(res_id):
    """`item_art` from the item tables alone, as typed.

    **A row states its rarity only where nothing can derive it.** A
    shaped row carries a TIER, and `TIER_RARITY` prices every tier
    word; a named row carries a NAME, and `NAME_RARITY` prices those.
    So adding a rarity to a table is adding a word to one of those two
    rather than editing every row, and a row that does state one wins
    over both.
    """
    for table in ITEM_TABLES:
        row = table.get(res_id)
        if row is None:
            continue
        icons = [i for i, field in enumerate(row)
                 if isinstance(field, str)
                 and (field.endswith(".png") or field == "")]
        if not icons:
            return None
        at = icons[0]
        after = row[at + 1:]
        if after:
            rarity = after[0]
        elif at >= 2:
            rarity = TIER_RARITY.get(row[1], "")
        else:
            rarity = NAME_RARITY.get(row[0], "")
        return ItemArt(row[at], rarity)
    return None

def get_level_from_exp(exp: int, exp_table: list | None = None) -> int:
    """Convert experience points to level with interpolation between
    the table's checkpoints.

    Uses floor semantics (truncation toward zero, equivalent for the
    positive values involved): a character whose exp interpolates to
    "level 59.95" is still in-game level 59, since leveling is discrete.
    The character only reaches level 60 when their exp meets the actual
    level-60 threshold. With every level's checkpoint firmly known there'd
    be no interpolation at all -- table look-ups would suffice -- but for
    the levels we haven't yet confirmed, floored interpolation gives the
    most defensible estimate (a strict lower bound on the level).
    """
    if exp_table is None:
        exp_table = CHARACTER_EXP_TABLE

    if exp <= 0:
        return 1

    prev_exp, prev_level = 0, 1
    for min_exp, lvl in exp_table:
        if exp < min_exp:
            if min_exp > prev_exp:
                progress = (exp - prev_exp) / (min_exp - prev_exp)
                # int() floors for non-negative values, which is what we want.
                return prev_level + int(progress * (lvl - prev_level))
            return prev_level
        prev_exp, prev_level = min_exp, lvl

    # Past the table -- return the highest level it DOCUMENTS, not a
    # hardcoded cap. Adding level-61/62 thresholds to the table extends
    # this to whatever its top entry is, with nothing here to update.
    return prev_level


def get_partner_level_from_exp(exp: int) -> int:
    """Convert partner card experience to level via PARTNER_EXP_TABLE.

    A straight table lookup across the whole exp range. **The low end
    is not linear** -- a shortcut of about 180 exp per level below 4000
    contradicts two confirmed readings, Douglas at exp=100 being level
    2 and Zatera at exp=1800 being level 10.
    """
    return get_level_from_exp(exp, PARTNER_EXP_TABLE)


# Affinity exp from each level to the next: the game client's
# `friendship_level` table (`docs/client_tables.py --audit` holds the
# two together). The capture sends the exp (`friendship_exp`) and the
# rewards CLAIMED (`friendship_reward_index`), never the level, and the
# stats follow the level: a battle sheet's flat layer fits the exp's
# level where the two differ. The Affinity screen's readings from 20 up,
# the Unigram unlocks at 3, 13 and 15 and every (exp, rewards claimed)
# pair on record agree with it.
AFFINITY_TO_NEXT = {
    1: 80, 2: 120, 3: 150, 4: 150,
    **dict.fromkeys(range(5, 15), 200),
    **dict.fromkeys(range(15, 20), 300),
    **dict.fromkeys(range(20, 30), 400),
    **dict.fromkeys(range(30, 40), 600),
}


def affinity_level(exp: int, claimed: int = 0) -> int:
    """The Affinity level `exp` reaches. Should the table ever stop short
    of level 1, below its lowest level the rewards `claimed` -- never
    more than the level -- stand in for it.

    The cap is the level after the table's last, reached on every
    level's exp summed. Both are worked out from the table on each call:
    the game client's table replaces this one's contents at launch
    (`client_overlay`), and a cap fixed here would stay the hand
    table's."""
    level = max(AFFINITY_TO_NEXT, default=0) + 1
    threshold = sum(AFFINITY_TO_NEXT.values())
    if exp >= threshold:
        return level
    while level - 1 in AFFINITY_TO_NEXT:
        level -= 1
        threshold -= AFFINITY_TO_NEXT[level]
        if exp >= threshold:
            return level
    return max(1, claimed)


def get_friendship_bonus(index: int) -> tuple[int, int, int]:
    """Cumulative (ATK, DEF, HP) bonus at the given affection level.

    Looks up the FRIENDSHIP_BONUSES table first (covers the in-game range,
    currently up to level 40); for levels above the table, derives the
    answer from the +3 ATK / +1 DEF / +3 HP cycle.

    Cycle math: counting cumulative bumps as the level increases,
        ATK steps fire at every 3rd level starting from 2: 2, 5, 8, ...
        DEF steps fire at every 3rd level starting from 3: 3, 6, 9, ...
        HP  steps fire at every 3rd level starting from 4: 4, 7, 10, ...
    yielding the closed-form expressions used below.
    """
    if index <= 1:
        return (0, 0, 0)
    for level, atk, def_, hp in FRIENDSHIP_BONUSES:
        if level == index:
            return (atk, def_, hp)
    # Beyond the table — extrapolate from the cycle. Verified against
    # the table's level-40 row (39, 13, 39): ATK=3*((40+1)//3)=39,
    # DEF=40//3=13, HP=3*((40-1)//3)=39.
    atk = 3 * ((index + 1) // 3)
    def_ = index // 3
    hp = 3 * ((index - 1) // 3)
    return (atk, def_, hp)
