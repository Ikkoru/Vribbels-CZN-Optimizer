"""Partner card data.

Each character equips one partner card, which contributes:

1. **Flat ATK/DEF/HP**, added before the inner-layer multipliers. Grows
   with partner level.
2. **Passive stat bonuses** (%), varying with limit break (E0-E4). See
   `get_partner_passive_stats`.
3. A named passive ability whose effect text scales with limit break —
   descriptive only, not in the stat math.

PARTNERS
========

res_id (int) → data dict::

    {
      "name":         "Alyssa",
      "grade":        4,                  # rarity / star count
      "class":        "Controller",       # determines base stat scaling
      "passive_name": "Alchemical Fruits",
      "passive_desc": "...{DEF%}% ...",   # templated effect text
      "values":       {...},              # template substitutions
      "stats":        {"DEF%": (12, 15, 18, 21, 24)},   # E0..E4
      "stats_conditional": {...},         # optional, same shape
    }

PARTNER_CLASS_STATS
===================

`(grade, class)` → base ATK/DEF/HP at level 60. Partners share base-stat
profiles at that granularity — two 4-star Controllers have the same
level-60 stats regardless of which they are. Verified against snapshot
data.

Below level 60 the game's curve is not linear. `table_partner_stats`
scales linearly from 0 at level 0 to base at level 60, which misses the
server by a point or two at 50 and above and by more lower down.
`get_partner_stats`, which the program asks, takes the server's reading
where `game_data.learned` holds one -- this partner's at that level,
else another of its grade and class, which share their curve -- and the
linear figure otherwise.

`get_partner_passive_stats` reads the five-tuple in `stats` by limit
break index (`conditional=True` reads `stats_conditional` instead).
ATK/DEF/HP % feed the OUTER multiplier; CRate / CDmg / Extra DMG% /
DoT% / Ego are flat additions.

Stat-name vocabulary
====================

**The optimizer reads ONLY the exact keys in `PARTNER_STAT_NAMES`
below.** Any other key is silently ignored — no error, no effect. That
tuple carries a comment per stat saying where it lands, and is what the
launch-time data check validates against.

Flat ATK/DEF/HP do NOT go here: they come from `PARTNER_CLASS_STATS` via
grade+class automatically.

`stats_conditional`
===================

Effects that are conditional in-game — stacking, triggered or
situational — go here rather than in `stats`. Same shape and vocabulary.
**Encode each value at the magnitude the optimizer should assume**;
convention is max stacks (e.g. Aria's Swelling Melody CDmg at x4).

Both dicts apply at full value to Final stats and the score. **Neither
counts toward the Have-at-least / Potential 7 comparison values** — the
in-game Potential 7 checks ignore every Partner PASSIVE bonus,
conditional or not. The Partner's flat class stats DO count there. The
conditional/unconditional split is kept in case a future consumer needs
it; entries with no conditional effects omit the field.

Markers
=======

`# this` on a `passive_name` / `ego_name` line means the entry's effect
text raises one of the eight stats but is not fully captured in `stats`
/ `stats_conditional` — an attention marker for uncaptured effects.
Fully-captured entries carry no marker.

The game client
===============

What the client states of a partner -- name, grade, class, passive
name, Ego name and cost, the passive's plain stat lines (`stats`), and
the level-60 flat stats behind `PARTNER_CLASS_STATS` -- is laid over
these tables at launch (`client_overlay`). This table is the fallback,
and keeps what the client holds no figure for: `stats_conditional`,
the `passive_desc` templates and `values`, the markers. A partner only
the client knows gets an entry from it alone, its passive drawn from
the client's lines.

An entry between `# client-based block start` and `# client-based block
end`, and a line marked `# client-based` -- here, in
`PARTNER_CLASS_STATS` and in the two pairing tables -- are the
client's: `docs/client_tables.py --ship` writes them, a patch's new
partner and a new combatant's pairing among them, and rewrites them at
the next (`client_sync`). Everything unmarked is the maintainer's, and
never rewritten.

Unknown partners
================

`get_partner` returns a generic placeholder for a res_id neither this
table nor the client knows; the UI shows "Unknown partner (res_id X,
instance Y)". Finding a res_id: `docs/game_data_files.md`.
"""

# The ONLY keys the optimizer reads from a partner's "stats" /
# "stats_conditional" dict. Exact-match: any other key is silently
# ignored -- no error, no effect -- so a typo costs the whole bonus.
# Flat ATK/DEF/HP are NOT here; those come from PARTNER_CLASS_STATS via
# grade+class automatically.
#
# ADD A NEWLY-RELEASED PARTNER STAT HERE. The launch-time data check
# validates every "stats" key against this tuple, so a stat missing here
# gets reported rather than silently dropped.
PARTNER_STAT_NAMES = (
    "ATK%",        # Attack %            -> outer ATK multiplier
    "DEF%",        # Defense %           -> outer DEF multiplier
    "HP%",         # Health %            -> outer HP multiplier
    "CRate",       # Crit Chance (Crit%) -> flat addition to Final CRate
    "CDmg",        # Crit DMG (CDMG)     -> flat addition to Final CDmg
    "Extra DMG%",  # Extra Attack DMG    -> flat addition to Extra DMG%
                   #                        (note the space!)
    "DoT%",        # DoT %               -> flat addition to DoT%
    "Ego",         # Ego                 -> flat addition to Ego
)

# Default partner data for unknown partners
DEFAULT_PARTNER = {
    "name": "Unknown",
    "grade": 5,
    "class": "Controller",
    "passive_name": "Unknown Passive",
    "passive_desc": "Unknown passive effect.",
    "values": {},
    "stats": {
          
        },
    "ego_name": "Unknown Skill",
    "ego_cost": 2,
    "ego_desc": "Unknown effect.",
}

# Unified partner card data: res_id -> all partner information
# Contains: name, grade, class, passive_name, passive_desc, values, stats, ego_name, ego_cost, ego_desc
PARTNERS = {
    20015: {
        "name": "Douglas",
        "grade": 3,
        "class": "Striker",
        "passive_name": "Guard",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nAt the start of battle, Damage dealt by the assigned combatant increases by {DMG%}% for 1 turn.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "DMG%": (8, 10, 12, 14, 16),
        },
        "stats": {
            "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Giant Bazooka",
        "ego_cost": 2,
        "ego_desc": "120% Damage to all enemies",
    },
    20010: {
        "name": "Nakia",
        "grade": 3,
        "class": "Ranger",
        "passive_name": "Hot-Blooded Soldier",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen an ally defeats an enemy, gain [Rear Support].\n[Rear Support]: +{DMG%}% Damage Amount to Attack Cards\nOn effect activation, decrease Rear Support by 1 (max 3 stacks).",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "DMG%": (10, 13, 15, 18, 20),
        },
        "stats": {
            "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Powerful Shot",
        "ego_cost": 2,
        "ego_desc": "Deal 200% Damage.",
    },
    20013: {
        "name": "Raidel",
        "grade": 3,
        "class": "Vanguard",
        "passive_name": "Strategic Analysis",
        "passive_desc": "Increase the assigned Combatant's Health by {HP%}%.\nIf the assigned Combatant is in a Counterattack state, increase Defense-Based Damage Amount by {DEFDAM%}%.",
        "values": {
            "HP%": (8, 10, 12, 14, 16),
            "DEFDAM%": (8, 10, 12, 14, 16),
        },
        "stats": {
            "HP%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Analyze Weakness",
        "ego_cost": 2,
        "ego_desc": "Gain 100% Shield. Gain 1 Counterattack.",
    },
    20016: {
        "name": "Yuri",
        "grade": 3,
        "class": "Hunter",
        "passive_name": "Cantrip",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nUpon the first shuffle, the assigned combatant's damage dealt is increased by {DMG%}%.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "DMG%": (8, 10, 12, 14, 16)
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Drone Deployment!",
        "ego_cost": 3,
        "ego_desc": "Draw 2",
    },
    20026: {
        "name": "Yvonne",
        "grade": 3,
        "class": "Controller",
        "passive_name": "Bless",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nWhen the assigned Combatant does not activate an Attack Card by the end of the turn, Heal {heal%}% to recover Health at the start of the next turn.",
        "values": {
            "DEF%": (8, 10, 12, 14, 16),
            "heal%": (30, 38, 45, 53, 60),
        },
        "stats": {
          "DEF%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Consecration",
        "ego_cost": 2,
        "ego_desc": "Heal 100%. For 1 turn, gain 1 Fortitude.",
    },
    20012: {
        "name": "Zatera",
        "grade": 3,
        "class": "Psionic",
        "passive_name": "Fortune Telling",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIf below 30% Health at the end of battle, recover {skill}% Health.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "skill": (4, 5, 6, 7, 8),
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Flower of Memory",
        "ego_cost": 2,
        "ego_desc": "Gain 200% Shield.",
    },
    20007: {
        "name": "Akad",
        "grade": 4,
        "class": "Hunter",
        "passive_name": "Self Defense",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of the assigned Combatant's Bullet cards by {BulletDMG%}%.\nWhen a Critical Hit is inflicted by the assigned Combatant for the first time, increase Damage Amount of Bullet cards by {BulletDMG2%}% for 1 turn.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "BulletDMG%": (10, 13, 15, 18, 20),
            "BulletDMG2%": (12, 15, 18, 21, 24),
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "What I Wished to Protect",
        "ego_cost": 2,
        "ego_desc": "For 1 turn, +25% Critical Chance of Designated Combatant's Attack cards.",
    },
    20003: {
        "name": "Alyssa",
        "grade": 4,
        "class": "Controller",
        "passive_name": "Alchemical Fruits",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nAt the end of battle, Recover {heal}% Health.",
        "values": {
            "DEF%": (12, 15, 18, 21, 24),
            "heal": (3, 3.8, 4.5, 5.3, 6),
        },
        "stats": {
          "DEF%": (12, 15, 18, 21, 24),
        },
        "ego_name": "Vitality Boosting Potion",
        "ego_cost": 2,
        "ego_desc": "Heal 100%. When in an Injured state, increase Healing Amount by 50%. 1 Morale for 1 turn.",
    },
    20001: {
        "name": "Arwen",
        "grade": 4,
        "class": "Controller",
        "passive_name": "Starshine Intellect",
        "passive_desc": "Increase the assigned Combatant's Health and Heal Amount by {HP%}%.\nAt the start of the turn, gain [Ponopoko's Cheer] for each enemy with an Anticipated Action in a Attack state.\n[Ponopoko's Cheer]: -{DR%}% Damage Amount taken\nOn effect activation, remove Ponopoko's Cheer (max 3 stacks)",
        "values": {
            "HP%": (8, 9, 10, 11, 12),
            "DR%": (10, 13, 15, 18, 20),
        },
        "stats": {
          "HP%": (8, 9, 10, 11, 12),
        },
        "ego_name": "Pokopo ponpon!",
        "ego_cost": 3,
        "ego_desc": "Heal 200%. Apply 1 Damage Reduction.",
    },
    20036: {
        "name": "Carroty",
        "grade": 4,
        "class": "Hunter",
        "passive_name": "Super Carrot Power!",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nAt the start of the turn, increase Damage Amount of 1 Attack Card of the assigned Combatant by {cardATK%}%.\nWhen the assigned Combatant creates a card for the first time, increase Damage Amount of Attack Cards by {cardATK%2}% for 1 turn.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "cardATK%": (10, 13, 15, 18, 20),
            "cardATK%2": (10, 13, 15, 18, 20),
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Eating Soft Carrots",
        "ego_cost": 2,
        "ego_desc": "Increase Damage Amount of cards created by Designated Combatant's ability by 20% for 1 turn.",
    },
    20011: {
        "name": "Daisy",
        "grade": 4,
        "class": "Ranger",
        "passive_name": "Dowsing",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of the assigned Combatant's Extra Attacks by {Extra DMG%}%.\nWhen the assigned Combatant Draws for the first time each turn using an ability, has a {MChance%}% chance to gain 1 Morale for 1 turn.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "Extra DMG%": (10, 13, 15, 18, 20),
            "MChance%": (20, 25, 30, 35, 40),
        },
        "stats": {
            "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Commencing Detection!",
        "ego_cost": 2,
        "ego_desc": "Gain 180% Shield. Gain 1 Morale for 1 turn.",
    },
    20027: {
        "name": "Eloise",
        "grade": 4,
        "class": "Psionic",
        "passive_name": "Technical Support",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of the assigned Combatant's Attack Cards by {atkcard%}%.\nThe first time the assigned Combatant either Exhausts a card or gains a Status Ailment card (includes cards that have been changed from Status Ailment cards), increases Damage Amount of Attack Cards by {atkcard%2}% for 1 turn.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "atkcard%": (10, 13, 15, 18, 20),
            "atkcard%2": (12, 15, 18, 21, 24),
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Activate Defense Module",
        "ego_cost": 3,
        "ego_desc": "For 1 turn, when a card is Exhausted through the assigned Combatant's ability or when the assigned Combatant's Exhaust card is activated, apply 1 Weaken to a random enemy.",
    },
    20033: {
        "name": "Lillian",
        "grade": 4,
        "class": "Striker",
        "passive_name": "Poltergeist",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\n+{atkDAM%}% Damage Amount to 1-Cost or lower Attack Cards of the assigned Combatant.\nWhen a Skill Card of the assigned Combatant is activated, +{atkDAM%2}% Damage Amount to Attack Cards for 1 turn. Stacks up to 3 times.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "atkDAM%": (10, 13, 15, 18, 20),
            "atkDAM%2": (10, 13, 15, 18, 20),
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Light of Judgment",
        "ego_cost": 3,
        "ego_desc": "Deal 100% Damage to all enemies. Draw 1 Attack card(s) from the assigned combatant with cost of less than or equal to 1.",
    },
    20032: {
        "name": "Rachel",
        "grade": 4,
        "class": "Vanguard",
        "passive_name": "Replenish Energy",
        "passive_desc": "The assigned combatant's skill card shield gain is increased by {shieldgain%}%.\nWhen the assigned combatant gains Shield, {counterchance%}% chance to gain 1 Counterattack.",
        "values": {
            "shieldgain%": (10, 13, 15, 18, 20),
            "counterchance%": (20, 25, 30, 35, 40),
        },
        "stats": {
        },
        "ego_name": "Hamburger Delivery, Sir!",
        "ego_cost": 2,
        "ego_desc": "Gain 100% Shield. Draw 1 Card.",
    },
    20035: {
        "name": "Ritochka",
        "grade": 4,
        "class": "Striker",
        "passive_name": "Construction Support",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\n+{Cost2DMG%}% Damage Amount to 2-Cost or higher Attack Cards of the assigned Combatant.\nAt the start of the turn, 1 of the assigned Combatant's attack cards gains +{CostScaleDMG%}% damage for every point of the total cost of attack cards.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "Cost2DMG%": (10, 13, 15, 18, 20),
            "CostScaleDMG%": (5, 7, 8, 9, 10),
        },
        "stats": {
          "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Workplace hazards ahead!",
        "ego_cost": 2,
        "ego_desc": "For 1 turn, 3 Morale.",
    },
    20025: {
        "name": "Rosaria",
        "grade": 4,
        "class": "Ranger",
        "passive_name": "Financial Support",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of the assigned Combatant's Extra Attacks by {Extra DMG}%.\nWhen the assigned Combatant activates an Upgrade or Skill Card, has a {MChance%}% chance to gain 1 Morale for 1 turn.",
        "values": {
            "ATK%": (8, 10, 12, 14, 16),
            "Extra DMG": (10, 13, 15, 18, 20),
            "MChance%": (25, 32, 38, 44, 50),
        },
        "stats": {
            "ATK%": (8, 10, 12, 14, 16),
        },
        "ego_name": "Security team, requesting support!",
        "ego_cost": 2,
        "ego_desc": "Draw 1 Enhanced Card(s).\nIf there are no Enhance Cards in the Draw Pile, Draw 1 Card.",
    },
    20024: {
        "name": "Wilhelmina",
        "grade": 4,
        "class": "Vanguard",
        "passive_name": "Battle Command",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\n+{DEFDAM%}% Defense-Based Damage Amount to the assigned Combatant's Attack Cards against targets in a Vulnerable state.",
        "values": {
            "DEF%": (12, 15, 18, 21, 24),
            "DEFDAM%": (10, 13, 15, 18, 20),
        },
        "stats": {
          "DEF%": (12, 15, 18, 21, 24),
        },
        "ego_name": "Tactical Command",
        "ego_cost": 2,
        "ego_desc": "For 1 turn, gain 2 Morale.\nFor 1 turn, gain 1 Fortitude.",
    },
    20008: {
        "name": "Anteia",
        "grade": 4.5,
        "class": "Psionic",
        "passive_name": "Clairvoyance",
        "passive_desc": "Increase the assigned Combatant's Attack, Health, and Damage Amount by {ATKHPDMG%}%.\nWhen a card is created by the assigned Combatant, +{CardDMG%}% Damage Amount to the assigned Combatant's Attack Cards for 1 turn (1 time per turn).",
        "values": {
            "ATKHPDMG%": (12, 14, 16, 18, 20),
            "CardDMG%": (8, 10, 12, 14, 16),
        },
        "stats": {
            "ATK%": (12, 14, 16, 18, 20),
            "HP%": (12, 14, 16, 18, 20),
        },
        "ego_name": "Scholarly Measures",
        "ego_cost": 2,
        "ego_desc": "180% Damage to all enemies. 1 Vulnerable.",
    },
    20005: {
        "name": "Eishlen",
        "grade": 4.5,
        "class": "Vanguard",
        "passive_name": "Arcane Wave",
        "passive_desc": "Increase the assigned Combatant's Defense, Health, and Shield Gain Amount by {DEFHPSHLD%}%.\nWhen the assigned Combatant gains Counterattack for the first time, +{Counter%}% Defense-Based Damage Amount.",
        "values": {
            "DEFHPSHLD%": (12, 14, 16, 18, 20),
            "Counter%": (15, 19, 23, 27, 30),
        },
        "stats": {
            "DEF%": (12, 14, 16, 18, 20),
            "HP%": (12, 14, 16, 18, 20),
        },
        "ego_name": "Innos's Guardian",
        "ego_cost": 4,
        "ego_desc": "100% shield\n50% Shield Retention for 1 turn (cannot stack)",
    },
    20006: {
        "name": "Nyx",
        "grade": 4.5,
        "class": "Controller",
        "passive_name": "Resonance",
        "passive_desc": "Increase the assigned Combatant's Defense, Health, and Heal Amount by {DEFHPHEAL%}%.\nOn Draw through an ability of the assigned Combatant, +{DMG%}% Damage Amount dealt by allies for 1 turn (1 time per turn).",
        "values": {
            "DEFHPHEAL%": (12, 14, 16, 18, 20),
            "DMG%": (8, 10, 12, 14, 16),
        },
        "stats": {
            "DEF%": (12, 14, 16, 18, 20),
            "HP%": (12, 14, 16, 18, 20),
        },
        "ego_name": "Errante Hurricane",
        "ego_cost": 4,
        "ego_desc": "Discard up to 3 cards, then Draw +1 cards equal to the number discarded.",
    },
    20019: {
        "name": "Priscilla",
        "grade": 4.5,
        "class": "Striker",
        "passive_name": "Arachnid Domain",
        "passive_desc": "Increase the assigned Combatant's Attack, Health, and Damage Amount by {ATKHPDMG%}%.\n+{RavagedDMG%}% Damage Amount dealt by the assigned Combatant to targets in a Ravage state.",
        "values": {
            "ATKHPDMG%": (12, 14, 16, 18, 20),
            "RavagedDMG%": (25, 32, 38, 44, 50),
        },
        "stats": {
            "ATK%": (12, 14, 16, 18, 20),
            "HP%": (12, 14, 16, 18, 20),
        },
        "ego_name": "Arachnid Web",
        "ego_cost": 2,
        "ego_desc": "Deal 250% Damage. Apply Weakness Attack to 1 assigned combatant's random Attack cards in hand.",
    },
    20014: {
        "name": "Serithea",
        "grade": 4.5,
        "class": "Hunter",
        "passive_name": "Ensemble",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\n+{CRate%}% Critical Chance to the assigned Combatant's Attack Cards.\n+{CDmg%}% Critical Damage when the assigned Combatant's Attack Card inflicts a Critical Hit. Can stack up to 5 times.",
        "values": {
            "ATK%": (12, 14, 16, 18, 20),
            "CRate%": (8, 10, 12, 14, 16),
            "CDmg%": (3, 3.5, 4, 4.5, 5),
        },
        "stats": {
            "ATK%": (12, 14, 16, 18, 20),
        },
        "stats_conditional": {
            "CRate": (8, 10, 12, 14, 16),  # Only assigned Combatant's Attack Cards
            "CDmg": (15, 17.5, 20, 22.5, 25),  # After a Critical hit of assigned Combatant (5 stacks / max 5 stacks)
        },
        "ego_name": "Crimson Romance",
        "ego_cost": 3,
        "ego_desc": "250% Damage. 2 Vulnerable.",
    },
    1058: {
        "name": "Solia",
        "grade": 4.5,
        "class": "Ranger",
        "passive_name": "Spacetime Warp",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\n+{ExtraDMG%}% Damage Amount to Extra Attacks dealt by the assigned Combatant.\nOn Draw through an ability of the assigned Combatant, +{CardDMG%}% Damage Amount to the assigned Combatant's Attack Cards for 1 turn (1 time per turn).",
        "values": {
            "ATK%": (12, 14, 16, 18, 20),
            "ExtraDMG%": (20, 25, 30, 35, 40),
            "CardDMG%": (10, 13, 15, 18, 20),
        },
        "stats": {
            "ATK%": (12, 14, 16, 18, 20),
        },
        "ego_name": "Spacetime Rift",
        "ego_cost": 3,
        "ego_desc": "250% Damage\nMark 1",
    },
    30045: {
        "name": "Asteria",
        "grade": 5,
        "class": "Striker",
        "passive_name": "Starshine-piercing Lighthouse",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\n+{Cost2DMG%}% Damage Amount to base 2-Cost or higher Attack Cards of the assigned Combatant.\nIncrease Damage Amount of the assigned Combatant's Pulverize cards by {PulverizeDMG%}%.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "Cost2DMG%": (30, 38, 45, 53, 60),
            "PulverizeDMG%": (20, 25, 30, 35, 40),
        },
        "stats": {
          "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Light of Ark",
        "ego_cost": 2,
        "ego_desc": "+40% Damage of the next Attack card used by the assigned Combatant for the total cost of all cards in the hand (Max 10).",
    },
    20021: {
        "name": "Bria",
        "grade": 5,
        "class": "Psionic",
        "passive_name": "Check the instructions",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen the assigned Combatant creates a card, gain Risk Factor Report\nRisk Factor Report: Increase Damage Amount of the assigned Combatant's Attack Cards by {RiskReportDMG%}% for 1 turn (max 3 stacks)\nWhen the assigned Combatant creates a Status Ailment card for the first time (includes cards that have been changed from Status Ailment cards), +{StatusDMG%}% Damage Amount to Attack Cards for 1 turn.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "RiskReportDMG%": (10, 13, 15, 18, 20),
            "StatusDMG%": (25, 32, 38, 44, 50),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Capable Secretary",
        "ego_cost": 3,
        "ego_desc": "Exhaust all Status Ailment Cards (including those that were originally Status Ailment) and Curse Cards from Discard Pile.\nIncrease Damage Amount of the assigned Combatant's Attack Cards by 10% for each card Exhausted for 1 turn.",
    },
    30054: {
        "name": "Erica",
        "grade": 5,
        "class": "Vanguard",
        "passive_name": "No Speeding!",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nIncrease Damage Amount of the assigned Combatant's Counterattacks by {CounterDMG%}%.\nWhen the assigned Combatant activates a Skill or Upgrade Card, has a {CounterChance%}% chance to gain Counterattack.",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "CounterDMG%": (15, 19, 23, 27, 30),
            "CounterChance%": (50, 63, 75, 88, 100),
        },
        "stats": {
          "DEF%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Crackdown Beam Bombardment",
        "ego_cost": 2,
        "ego_desc": "200% Defense-Based Damage to all enemies.\n1 Counterattack to the assigned Combatant.\nIf the Anticipated Action of any enemy is an attack, 1 Counterattack to the assigned Combatant.",
    },
    20004: {
        "name": "Janet",
        "grade": 5,
        "class": "Hunter",
        "passive_name": "Understanding and Ideas",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\n+{CritCost1%}% Critical Chance to 1-Cost or lower Attack Cards of the assigned Combatant.\nWhen the assigned Combatant activates 5 Bullet cards, create a random Handgun Bullet card. Increase Damage Amount of the created card by {HandgunDMG%}%.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "CritCost1%": (9, 12, 14, 16, 18),
            "HandgunDMG%": (50, 88, 125, 163, 200),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (9, 12, 14, 16, 18),  # Only Attack Cards with Cost 1 or less
        },
        "ego_name": "Ultimate Missile Turret!",
        "ego_cost": 3,
        "ego_desc": "150% Damage to all enemies.\nIncrease Damage Amount of Designated Combatant's Bullets by 20% for 1 turn.",
    },
    20030: {
        "name": "Kiara",
        "grade": 5,
        "class": "Hunter",
        "passive_name": "Analyze Weakness",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen 10 or more cards are in the Graveyard, increase Damage Amount of the assigned Combatant's Attack Cards by {GraveDMG%}%.\nWhen a card is Discarded through an ability of the assigned Combatant, +{DiscardDMG%}% Damage Amount to the assigned Combatant's Attack Cards for 1 turn (1 time per turn).",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "GraveDMG%": (15, 19, 23, 27, 30),
            "DiscardDMG%": (25, 32, 38, 44, 50),
        },
        "stats": {
          "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Lumina Explosion",
        "ego_cost": 3,
        "ego_desc": "200% Damage. +20% Damage by the number of cards in Graveyard.",
    },
    20037: {
        "name": "Marianne",
        "grade": 5,
        "class": "Striker",
        "passive_name": "Eyes on the Target",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount dealt by the assigned Combatant to targets in a Ravage state by {RavagedDMG%}%.\nAlways apply the assigned Combatant's Basic Cards as Weakness Damage, and +{WeakDMG%}% Weakness Damage Amount",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "RavagedDMG%": (15, 19, 23, 27, 30),
            "WeakDMG%": (5, 10, 15, 20, 25),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Blood Stalker",
        "ego_cost": 3,
        "ego_desc": "Deal 350% Damage.",
    },
    30051: {
        "name": "Marin",
        "grade": 5,
        "class": "Ranger",
        "passive_name": "Raging Wave",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of Extra Attacks of cards created by the assigned Combatant's abilities by {ExtraDMG%}%.\nWhen a Skill Card of the assigned Combatant is activated, +{SkillExtra%}% Damage Amount to the assigned Combatant's Extra Attacks for 1 turn (1 time per turn).",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "ExtraDMG%": (15, 19, 23, 27, 30),
            "SkillExtra%": (25, 32, 38, 44, 50),
        },
        "stats": {
          "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Azure Fury",
        "ego_cost": 3,
        "ego_desc": "200% Damage to all enemies. Draw 1 skill card.",
    },
    30052: {
        "name": "Noel",
        "grade": 5,
        "class": "Controller",
        "passive_name": "Hymn of Blessing",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nIncrease Damage, Shield Gain, and Heal Amounts of the assigned Combatant's Retain cards by {RetainBonus%}%.\nAt the end of the turn, deal Fixed Damage to all enemies equal to {FixedDMG%}% for each retained card of the assigned combatant. +5% Damage for enemies with the Instinct attribute.",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "RetainBonus%": (15, 19, 23, 27, 30),
            "FixedDMG%": (15, 19, 23, 27, 30),
        },
        "stats": {
          "DEF%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Legato of Faith",
        "ego_cost": 3,
        "ego_desc": "Heal 100%. Activate the Retain effect of all cards held by the assigned combatant.",
    },
    20034: {
        "name": "Scarlet",
        "grade": 5,
        "class": "Striker",
        "passive_name": "Noose of Mastery",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIf the assigned Combatant's card was activated just before, +{ChainDMG%}% Damage Amount to Attack Cards. Can stack up to 2 times and is removed when a different Combatant's card is activated.\nEach time 2 of the assigned Combatant's cards are activated, gain Focus.\nFocus: Increase Damage Amount of the assigned Combatant's Attack Cards by {FocusDMG%}%\nOn effect activation, decrease Focus by 1, and when another Combatant's card is activated, remove Focus",
        "values": {
            "ATK%":      (16, 18, 20, 22, 24),
            "ChainDMG%": (15, 19, 23, 27, 30),
            "FocusDMG%": (20, 25, 30, 35, 40),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Binding Knot",
        "ego_cost": 3,
        "ego_desc": "Deal 250% Damage. +10% assigned Combatant's Attack Card Damage Amount for each owned buff for 1 turn.",
    },
    20038: {
        "name": "Tina",
        "grade": 5,
        "class": "Ranger",
        "passive_name": "Communication Support",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of Order Attribute Extra Attacks by {OrderExtra%}%.\n+{TargetExtra%}% Damage Amount to Extra Attacks activated through Targeting Attack Cards.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "OrderExtra%": (15, 19, 23, 27, 30),
            "TargetExtra%": (25, 32, 38, 44, 50),
        },
        "stats": {
          "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Target confirmed, initiating support!",
        "ego_cost": 2,
        "ego_desc": "Draw 1. Increase the combatant's Extra Attack damage by 30% for 1 turn.",
    },
    20009: {
        "name": "Zeta",
        "grade": 5,
        "class": "Vanguard",
        "passive_name": "Deadly Poison",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nIncrease Defense-Based Damage Amount of the assigned Combatant's Instinct Cards by {InstDMG%}%.\n+{CelestialBonus%}% Defense-Based Damage and Shield Gain Amounts to the assigned Combatant's Celestial cards",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "InstDMG%": (15, 19, 23, 27, 30),
            "CelestialBonus%": (25, 32, 38, 44, 50),
        },
        "stats": {
          "DEF%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Undertaking the Mission",
        "ego_cost": 2,
        "ego_desc": "200% Defense-Based Damage. Draws 1 highest-cost card.",
    },
    30044: {
        "name": "Westmacott",
        "grade": 5,
        "class": "Striker",
        "passive_name": "Gleaming Deduction",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen an Attack Card of the assigned Combatant is Drawn through that Combatant's ability, +{DrawnDMG%}% Damage Amount to that card for 1 turn.\nIncrease Damage Amount of the assigned Combatant's cards that have Inspiration by {InspireDMG%}%.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "DrawnDMG%": (25, 32, 38, 44, 50),
            "InspireDMG%": (20, 25, 30, 35, 40),
        },
        "stats": {
          "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Clue Spotted",
        "ego_cost": 2,
        "ego_desc": "Move 1 card from hand to Draw Pile. Draw 2 assigned Combatant cards.",
    },
    30046: {
        "name": "Itsuku",
        "grade": 5,
        "class": "Psionic",
        "passive_name": "Tranquil Marker",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nEach time the assigned Combatant's cards stack, increase Damage Amount of Attack Cards by {StackDMG%}%. Can stack up to 3 times.\nEach time the assigned Combatant Hits 2 times with 1 Attack Card, inflict {FixedDMG%}% Fixed Damage on the target.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "StackDMG%": (5, 7, 8, 9, 10),
            "FixedDMG%": (60, 75, 90, 105, 120),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Moonlit Leisure",
        "ego_cost": 3,
        "ego_desc": "200% Damage to all enemies\n2 Fierce Winds to the assigned Combatant",
    },
    30076: {
        "name": "Peko",
        "grade": 5,
        "class": "Hunter",
        "passive_name": "Peko's Multi-Purpose Kit",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen the assigned Combatant's card moves from Graveyard to hand, gain 1 Repairs Complete!.\nRepairs Complete!: +{RepairsDMG%}% Damage Amount to the assigned Combatant's Attack Cards (max 1 stack)\nIncrease Damage Amount of the assigned Combatant's Attack Cards by {RavagedDMG%}% when used against targets in a Ravage state.",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "RepairsDMG%": (40, 50, 60, 70, 80),
            "RavagedDMG%": (20, 25, 30, 35, 40),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Overclock Beacon",
        "ego_cost": 3,
        "ego_desc": "When an ally inflicts Ravage, 1 Overclock to the assigned Combatant (1 per turn).",
    },
    20002: {
        "name": "Gaya",
        "grade": 5,
        "class": "Controller",
        "passive_name": "Snow Upon the Heart",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\n+{DEFDAM%}% Defense-Based Damage Amount to the assigned Combatant's Instinct Cards.\nWhen a base 6-Cost Unique Attack Card of the assigned Combatant is activated, +{DMG%}% Damage Amount to allies (cannot stack).",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "DEFDAM%": (20, 25, 30, 35, 40),
            "DMG%": (20, 25, 30, 35, 40),
        },
        "stats": {
            "DEF%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Ice Wyrm's Roar",
        "ego_cost": 3,
        "ego_desc": "60% Defense-Based Damage x 4.\nDraw 1 Attack Card(s).",
    },
    30091: {
        "name": "Alcea",
        "grade": 5,
        "class": "Vanguard",
        "passive_name": "You're Quite High Maintenance",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nWhen an Exhaust card of the assigned Combatant is Exhausted or activated, increase Defense-Based Damage Amount of the next Attack Card activated by {DEFDAM%}% (cannot stack).\nWhen a 2-Cost or higher card of the assigned Combatant is Exhausted, gain {FixedShield%}% Fixed Shield (1 time per turn).",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "DEFDAM%": (20, 25, 30, 35, 40),
            "FixedShield%": (100, 125, 150, 175, 200),
        },
        "stats": {
            "DEF%": (16, 18, 20, 22, 24),
        },
        "ego_name": "If You Require Assistance",
        "ego_cost": 3,
        "ego_desc": "250% Defense-Based Damage.\n5 Caustic Remarks.",
    },
    30085: {
        "name": "Tiana",
        "grade": 5,
        "class": "Controller",
        "passive_name": "Star in the Darkness",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nWhen the assigned Combatant creates 3 Exhaust cards, increase Damage Amount of the next Attack Card of allies activated by {DMG%}% (max 2stacks).\nWhen the assigned Combatant has activated both Shield Gain and Heal through Order Cards, +{CRITRATE%}% Critical Chance to allies for 1 turn (cannot stack).",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "DMG%": (15, 19, 23, 27, 30),
            "CRITRATE%": (6, 8, 9, 11, 12),
        },
        "stats": {
            "DEF%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (6, 8, 9, 11, 12),  # After the assigned Combatant activates both Shield gain and Heal using Order Cards (for 1 turn)
        },
        "ego_name": "Phase Alignment",
        "ego_cost": 3,
        "ego_desc": "Draw 1 Exhaust Card\nDraw 1 Exhaust card the next 2 times Ego Skill is used\nDecrease the Cost of the next Ego Skill used by 1",
    },
    1025: {
        "name": "Ivy",
        "grade": 5,
        "class": "Psionic",
        "passive_name": "All of Me",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen a 2-Cost or higher Justice-Attribute Attack Card of the assigned Combatant is activated, increase Damage Amount of the assigned Combatant's next Attack Card activated by {2COSTDMG%}%.\nIf a 2-, 3-, or 4-Cost Attack Card of the assigned Combatant is activated, gain 1 Premonition (max 1 time each).\nPremonition: Increase the assigned Combatant's Damage Amount by {IMPLY%}% (max 3 stacks)",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "2COSTDMG%": (25, 32, 38, 44, 50),
            "IMPLY%": (5, 7, 8, 9, 10),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "ego_name": "A New Visitor",
        "ego_cost": 3,
        "ego_desc": "2 Illusory Erosion\nIncrease Damage Amount taken from 2-Cost or higher Attack Cards of the assigned Combatant by 20%\nAt the end of the turn, Decrease 1 Illusory Erosion",
    },
    30053: {
        "name": "Sophia",
        "grade": 5,
        "class": "Hunter",
        "passive_name": "Milky Way Chorus",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen a Passion Quietus card of the assigned Combatant is Discarded, +{CDMG%}% Critical Damage (max 4 stacks).\nWhen 3 Bullet cards are Discarded, the assigned Combatant performs a {EXTRADMG%}% Extra Attack on a random enemy (2 times per turn).",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "CDMG%": (5, 7, 8, 9, 10),
            "EXTRADMG%": (200, 250, 300, 350, 400),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CDmg": (20, 28, 32, 36, 40),  # After a Passion Quietus card of the assigned Combatant is Discarded (4 stacks / max 4 stacks)
        },
        "ego_name": "Always Cheer For You",
        "ego_cost": 3,
        "ego_desc": "3 Die-hard Fan to the assigned Combatant\nDraw 1\nDiscard up to 2 card(s) in hand\n\nDie-hard Fan\n+40% Damage Amount to Extra Attacks of the assigned Combatant\nAt the end of the turn, decrease Die-hard Fan by 1",
    },
    30094: {
        "name": "Sylvia",
        "grade": 5,
        "class": "Ranger",
        "passive_name": "Auroric Wingbeats",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nEach time the assigned Combatant's Linked cards are used or Discarded, gain 1 Zephyr.\nWhen Zephyr reaches 3 stacks, +{CDMG%}% Critical Damage to the assigned Combatant.\nZephyr: +{ZEPHYRDMG%}% Damage Amount to the assigned Combatant's Passion Attack Cards (max 3 stacks)",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "CDMG%": (20, 25, 30, 35, 40),
            "ZEPHYRDMG%": (15, 19, 23, 27, 30),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CDmg": (20, 28, 32, 36, 40),  # After assigned Combatant's Linked cards are used manually or Discarded 3 times.
                                           # Also +10/+20 from Ego Skill? Not sure if Ego skills should be counted or not...
        },
        "ego_name": "Field Overview",  # this # TBD
        "ego_cost": 2,
        "ego_desc": "Select up to 2 cards in hand, apply Linked\nIf a selected card is the assigned Combatant's Linked card, +10% Critical Damage to assigned Combatant for each",
    },
    30095: {
        "name": "Clara",
        "grade": 5,
        "class": "Vanguard",
        "passive_name": "Dreamwoven Prism",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nWhen a card with the Blessing effect applied by the assigned Combatant is activated, Fixed Heal {HEAL%}% (5 times per turn).\nWhen the assigned Combatant's Blessing card is activated, allies gain 1 Prism.\nPrism: Increase Damage Amount of Attack Cards and Shield Gain Amount of Skill Cards by {PRISMDMG%}% (max 4 stacks)",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "HEAL%": (40, 45, 50, 55, 60),
            "PRISMDMG%": (5, 7, 8, 9, 10),
        },
        "stats": {
            "DEF%": (16, 18, 20, 22, 24),
        },
        "ego_name": "Genius Stage Director",
        "ego_cost": 3,
        "ego_desc": "200% Shield\nSelect and Draw 2 Blessing card(s) from Draw Pile",
    },
    1070: {
        "name": "Aria",
        "grade": 5,
        "class": "Psionic",
        "passive_name": "Aria On Stage",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nIncrease Damage Amount of the assigned Combatant's Basic Attack Cards by {BasicDMG%}% for each Basic Attack Card that shares the same name (max {MaxBasicDMG%}%).\nWhen a Basic Attack Card is activated, the assigned Combatant gains 1 Swelling Melody.\nSwelling Melody: +{CDMG%}% Critical Damage to the assigned Combatant (max 4 stacks)",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "BasicDMG%": (4, 5, 6, 7, 8),
            "MaxBasicDMG%": (24, 30, 36, 42, 48),
            "CDMG%": (5, 7, 8, 9, 10),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CDmg": (20, 28, 32, 36, 40),  # After a Basic Attack Card is activated (4 stacks / max 4 stacks)
        },
        "ego_name": "An Aria For You",
        "ego_cost": 2,
        "ego_desc": "Increase Damage Amount of assigned Combatant's Basic Attack Cards by 20%.\nIf assigned Combatant's Ego Skill was used, decrease Cost of assigned Combatant's Basic Attack Cards by 1 for 1 turn",
    },
    30092: {
        "name": "Ruixiang",
        "grade": 5,
        "class": "Ranger",
        "passive_name": "A Pleasant Aroma Lingers",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nEach time the assigned Combatant creates a Void-Attribute Attack Card in Draw Pile, gain 1 Gentle Aroma.\nWhen Gentle Aroma reaches 5 stacks, +{CDMG%}% Critical Damage to the assigned Combatant.\nGentle Aroma: +{AromaDMG%}% Damage Amount to the assigned Combatant (max 5 stacks)",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "CDMG%": (20, 25, 30, 35, 40),
            "AromaDMG%": (5, 7, 8, 9, 10),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CDmg": (20, 25, 30, 35, 40),  # When 5 or more Void Attack Cards are created in the Draw Pile
        },
        "ego_name": "Incense",
        "ego_cost": 3,
        "ego_desc": "Draw 1 of the assigned Combatant's Attack Cards\nIf the Cost of that card is either 0 or X, Draw 2",
    },
    30114: {
        "name": "Eunie",
        "grade": 5,
        "class": "Ranger",
        "passive_name": "Battlefield Saturation Doctrine",
        "passive_desc": "Increase Attack of the assigned Combatant by {ATK%}%.\nWhen the assigned Combatant creates an Instinct-Attribute Attack Card in Draw Pile, increase Damage Amount of the Extra Attack of that card by {CreatedExtraDMG%}% until activated.\nIf that card is an Unusable card, gain 1 Preparing Live Rounds.\nPreparing Live Rounds: +{Crit%}% Critical Chance to the assigned Combatant (cannot stack)",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "CreatedExtraDMG%": (40, 50, 60, 70, 80),
            "Crit%": (10, 13, 15, 18, 20),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (10, 13, 15, 18, 20),  # When an Unusable Instinct-Attribute Attack Card is created in the Draw Pile by the assigned Combatant (max 1 stack)
        },
        "ego_name": "Lay Down Suppressive Fire!",
        "ego_cost": 3,
        "ego_desc": "80% Damage × 3 to all enemies\n1 Leaving the Rest to You!, and when an enemy is defeated by allies, 1 Ammo Transfer to the assigned Combatant for each defeated\n\nLeaving the Rest to You!:\nWhen attacked, apply 1 Ammo Transfer to the assigned Combatant\nOn effect activation, decrease Leaving the Rest to You! by 1\n\nAmmo Transfer:\nIncrease Damage Amount of the assigned Combatant’s next Extra Attack by 40%\nOn effect activation, remove Ammo Transfer",
    },
    30116: {
        "name": "Licinia",
        "grade": 5,
        "class": "Striker",
        "passive_name": "Poison-Laced Atonement",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen Fracture is applied through an ability of the assigned Combatant, +{PostFracCrit%}% to Critical Chance (cannot stack).\nWhen Fracture is activated through an ability of the assigned Combatant, inflict 1 Virutoxin on the target.\nVirutoxin: Increase Damage Amount taken from the assigned Combatant by {PostFracProcDMG%}% (max 4 stacks)",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "PostFracCrit%": (10, 13, 15, 18, 20),
            "PostFracProcDMG%": (4, 5, 6, 7, 8),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (10, 13, 15, 18, 20),  # After Fracture is applied (max 1 stack)
        },
        "ego_name": "Blossoming Venom",
        "ego_cost": 3,
        "ego_desc": "Gain 1 AP\n3 Paralytic Poison to all enemies\nParalytic Poison: When attacked by a card of the assigned Combatant, 1 Fracture\nAt the end of the turn decrease Paralytic Poison by 1",
    },
    30118: {
        "name": "Emilie",
        "grade": 5,
        "class": "Psionic",
        "passive_name": "As My Mistress Wishes",
        "passive_desc": "Increase the assigned Combatant's Attack by {ATK%}%.\nWhen Fracture is inflicted through a card of the assigned Combatant, +{PostFracCrit%}% to Critical Chance and increase Damage Amount of ally Fracture and Scorched by {FracScorDMG%}% (cannot stack).",
        "values": {
            "ATK%": (16, 18, 20, 22, 24),
            "PostFracCrit%": (10, 13, 15, 18, 20),
            "FracScorDMG%": (15, 19, 23, 27, 30),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (10, 13, 15, 18, 20),  # After Fracture is applied (max 1 stack)
        },
        "ego_name": "For My Mistress",
        "ego_cost": 2,
        "ego_desc": "300% Damage\n2 Sensory Deprivation\n\nSensory Deprivation: Increase Damage Amount taken from the assigned Combatant's DoT effects by 20%\nAt the end of the turn, decrease Sensory Deprivation by 1",
    },
    30135: {
        "name": "Sig",
        "grade": 5,
        "class": "Striker",
        "passive_name": "Child of the Cycle",
        "passive_desc": "Increase the assigned Combatant's Attack by {v1}%.\nWhen a Justice Card of the assigned Combatant is polarized, +{v2}% to Critical Chance (cannot stack).\nWhen the assigned Combatant's Bind card is stacked, gain 1 Memory of a Past Life.\nMemory of a Past Life: +{v3}% Critical Damage to the assigned Combatant and an additional +{v4}% Critical Damage to the assigned Combatant's Unique Attack Cards (cannot stack)",
        "values": {
            "v1": (16, 18, 20, 22, 24),
            "v2": (10, 13, 15, 18, 20),
            "v3": (15, 19, 23, 27, 30),
            "v4": (15, 19, 23, 27, 30),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (10, 13, 15, 18, 20),  # After Justice card is polarized (max 1 stack)
            "CDmg": (15, 19, 23, 27, 30),  # After Bind card is stacked (max 1 stack)
        },
        "ego_name": "Frail Dominion of Kyrken",
        "ego_cost": 3,
        "ego_desc": "2 Dominion Shard to the assigned Combatant\nIncrease Damage Amount of the assigned Combatant's Justice Attack Cards by 50% for 2 turns",
    },
    20023: {
        "name": "Blanche",  # client-based block start
        "grade": 4.5,
        "class": "Vanguard",
        "passive_name": "Blood Detection",
        "passive_desc": "Increase the assigned Combatant's Defense by {v1}%.\nEach time the assigned Combatant Draws a 2-Cost or higher card, gain {v2}% Shield",
        "values": {
            "v1": (18, 21, 24, 27, 30),
            "v2": (25, 32, 38, 44, 50),
        },
        "stats": {
            "DEF%": (18, 21, 24, 27, 30),
        },
        "ego_name": "Here's a shot!",
        "ego_cost": 3,
        "ego_desc": "Draw 1\nHeal 100% equal to that card's cost",
        "from_client": True,  # client-based block end
    },
    20028: {
        "name": "Capri",  # client-based block start
        "grade": 4.5,
        "class": "Ranger",
        "passive_name": "Super Cute Quantum Computer",
        "passive_desc": "Increase the assigned Combatant's Attack by {v1}%.\nWhen a Skill Card of the assigned Combatant is activated, increase the assigned Combatant's Damage dealt by {v2}% for a turn. Can stack up to max 3 times.",
        "values": {
            "v1": (18, 21, 24, 27, 30),
            "v2": (5, 7, 8, 9, 10),
        },
        "stats": {
            "ATK%": (18, 21, 24, 27, 30),
        },
        "ego_name": "High-Powered Beam Shooter",
        "ego_cost": 2,
        "ego_desc": "150% Damage to all enemies\n1 Tenacity Damage\nIncrease Action Count by 3",
        "from_client": True,  # client-based block end
    },
    30137: {
        "name": "Vivian",
        "grade": 5,
        "class": "Controller",
        "passive_name": "Ring of Black Smoke",
        "passive_desc": "Increase the assigned Combatant's Defense by {v1}%.\nWhen a Bind count of 4 or higher is reached on a card of the assigned Combatant, increase Damage Amount of Attack Cards of Justice Attribute allies by {v2}% (cannot stack).\nWhen a Justice Bind card of the assigned Combatant is stacked, +{v3}% Critical Chance to Justice Attribute allies for 1 turn (cannot stack).",
        "values": {
            "v1": (16, 18, 20, 22, 24),
            "v2": (20, 25, 30, 35, 40),
            "v3": (6, 8, 9, 11, 12),
        },
        "stats": {
            "DEF%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (6, 8, 9, 11, 12),  # After a Justice Bind card is stacked (1 turn, max 1 stack)
        },
        "ego_name": "Freyjaen Fog",
        "ego_cost": 3,
        "ego_desc": "Draw 2\nFor each Justice Card in hand, increase Damage Amount of ally Attack Cards by 20% for 1 turn (max 5 stack(s))",
    },
    30139: {
        "name": "Edelyn",
        "grade": 5,
        "class": "Hunter",
        "passive_name": "Flawless Assistance",
        "passive_desc": "Increase the assigned Combatant's Attack by {v1}%.\nWhen the Bind effect on a card of the assigned Combatant is stacked, +{v2}% Critical Chance to the assigned Combatant (cannot stack).\nAfter the Bind effect on a card of the assigned Combatant is stacked, gain 1 Thorough Protection.\nThorough Protection: +{v3}% Critical Damage to ally Justice Attack Cards (max 3 stacks)",
        "values": {
            "v1": (16, 18, 20, 22, 24),
            "v2": (10, 13, 15, 17, 20),
            "v3": (5, 7, 8, 9, 10),
        },
        "stats": {
            "ATK%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (10, 13, 15, 17, 20),  # After a Bind effect is stacked (max 1 stack)
            "CDmg": (15, 21, 24, 27, 30),  # Thorough Protection x3, Justice Attack Cards
        },
        "ego_name": "Precise Support",
        "ego_cost": 2,
        "ego_desc": "Increase Damage Amount of the assigned Combatant's Justice Attack Cards by 50% for 3 turn(s)",
    },
    30143: {
        "name": "Tonya",
        "grade": 5,
        "class": "Controller",
        "passive_name": "Excellent Kitchen Assistant",
        "passive_desc": "Increase the assigned Combatant's Defense by {DEF%}%.\nWhen a Void-Attribute Status Ailment Card is created through an ability of the assigned Combatant, increase Damage Amount of Void-Attribute allies by {DMG%}%, and for 1 turn, +{CRate%}% Critical Chance to Void-Attribute allies (cannot stack).",
        "values": {
            "DEF%": (16, 18, 20, 22, 24),
            "DMG%": (20, 25, 30, 35, 40),
            "CRate%": (6, 8, 9, 11, 12),
        },
        "stats": {
            "DEF%": (16, 18, 20, 22, 24),
        },
        "stats_conditional": {
            "CRate": (6, 8, 9, 11, 12),  # After a Void Status Ailment Card is created (cannot stack)
        },
        "ego_name": "Leave the Prep to Me",
        "ego_cost": 2,
        "ego_desc": "270% Defense-Based Damage\nWhen a Status Ailment Card is created through an ability of the assigned Combatant, gain 1 AP (max 2 time(s))",
    },
}

# Base stats by grade and class at level 60
# Offensive classes (Hunter, Psionic, Ranger, Striker): High ATK, low DEF
# Defensive classes (Controller, Vanguard): Low ATK, high DEF
#
# ADD A NEWLY-RELEASED GRADE TIER HERE, one row per class. A partner
# whose (grade, class) pair has no row falls back to a generic stat
# block in get_partner_base_stats -- plausible numbers that are wrong
# for every build using that partner, with nothing visibly broken. The
# launch-time data check requires every partner's pair to be a key here,
# so this table is the only place a new tier needs adding.
PARTNER_CLASS_STATS = {
    # 3-star classes
    (3, "Hunter"):     {"atk": 89, "def": 5, "hp": 85},
    (3, "Psionic"):    {"atk": 89, "def": 5, "hp": 85},
    (3, "Ranger"):     {"atk": 89, "def": 5, "hp": 85},
    (3, "Striker"):    {"atk": 89, "def": 5, "hp": 85},
    (3, "Controller"): {"atk": 5, "def": 36, "hp": 85},
    (3, "Vanguard"):   {"atk": 5, "def": 36, "hp": 85},
    # 4-star classes
    (4, "Hunter"):     {"atk": 101, "def": 5, "hp": 95},
    (4, "Psionic"):    {"atk": 101, "def": 5, "hp": 95},
    (4, "Ranger"):     {"atk": 101, "def": 5, "hp": 95},
    (4, "Striker"):    {"atk": 101, "def": 5, "hp": 95},
    (4, "Controller"): {"atk": 5, "def": 40, "hp": 95},
    (4, "Vanguard"):   {"atk": 5, "def": 40, "hp": 95},
    # 5-star Arkhianon Supply classes (Seasonal Pass)
    (4.5, "Hunter"):     {"atk": 113, "def": 5, "hp": 105},
    (4.5, "Psionic"):    {"atk": 113, "def": 5, "hp": 105},
    (4.5, "Ranger"):     {"atk": 113, "def": 5, "hp": 105},
    (4.5, "Striker"):    {"atk": 113, "def": 5, "hp": 105},
    (4.5, "Controller"): {"atk": 5, "def": 44, "hp": 105},
    (4.5, "Vanguard"):   {"atk": 5, "def": 44, "hp": 105},
    # 5-star classes
    (5, "Hunter"):     {"atk": 155, "def": 5, "hp": 144},
    (5, "Psionic"):    {"atk": 155, "def": 5, "hp": 144},
    (5, "Ranger"):     {"atk": 155, "def": 5, "hp": 144},
    (5, "Striker"):    {"atk": 155, "def": 5, "hp": 144},
    (5, "Controller"): {"atk": 5, "def": 61, "hp": 144},
    (5, "Vanguard"):   {"atk": 5, "def": 61, "hp": 144},
}


def get_partner(res_id: int) -> dict:
    """Get partner data by res_id, returning DEFAULT_PARTNER if not found."""
    return PARTNERS.get(res_id, DEFAULT_PARTNER)


def get_value_for_ego_level(values_tuple: tuple, limit_break: int) -> float:
    """Get the value from a 5-element tuple based on limit_break (0-4)."""
    if not values_tuple or len(values_tuple) < 5:
        return 0
    index = max(0, min(4, limit_break))  # Clamp to 0-4
    return values_tuple[index]


def get_partner_base_stats(res_id: int) -> dict:
    """Get base stats for a partner card based on its grade and class."""
    partner = get_partner(res_id)
    grade = partner.get("grade", 3)
    partner_class = partner.get("class", "Controller")
    base = PARTNER_CLASS_STATS.get((grade, partner_class), {"atk": 85, "def": 5, "hp": 90})
    return base


# {partner res_id: [(atk, def, hp) at each level from 1]}: the game
# client's own curve (`game_client.partner_curves`), laid here by
# `game_data.client_overlay`. Empty with no client and no shipped
# extract, when the linear estimate below stands in.
PARTNER_CURVES = {}


def table_partner_stats(res_id: int, level: int) -> dict:
    """ATK / DEF / HP for a partner at the given level, from the tables.

    The client's curve where it holds this partner and level: exact at
    every level. Else LINEAR from 0 at level 0 to the class's level-60
    figures, `floor(base * level / 60)`: exact at 60, a point or two out
    at 50 and above and more lower down. What the audit and the checks
    hold the server against; the program asks `get_partner_stats`.

    A level past the curve's top, or past 60 on the linear estimate,
    reads more than the top: callers clamp.
    """
    curve = PARTNER_CURVES.get(res_id)
    if curve and 1 <= level <= len(curve):
        atk, def_, hp = curve[level - 1]
        return {"atk": atk, "def": def_, "hp": hp}
    base = get_partner_base_stats(res_id)
    scale = level / 60.0
    return {
        "atk": int(base["atk"] * scale),
        "def": int(base["def"] * scale),
        "hp": int(base["hp"] * scale),
    }


def get_partner_stats(res_id: int, level: int) -> dict:
    """ATK / DEF / HP for a partner at the given level: the server's
    reading where `game_data.learned` holds one of this partner, which
    stands over the client should the two disagree; else the client's
    curve; else another reading of the same grade and class, which
    share the curve; else `table_partner_stats`."""
    from game_data import learned
    known = (learned.PARTNER_FLATS.get(res_id) or {}).get(level)
    curve = PARTNER_CURVES.get(res_id)
    if known is None and curve and 1 <= level <= len(curve):
        return table_partner_stats(res_id, level)
    if known is None and learned.PARTNER_FLATS:
        mine = get_partner(res_id)
        pair = (mine.get("grade"), mine.get("class"))
        known = next((levels[level]
                      for pid, levels in sorted(learned.PARTNER_FLATS.items())
                      if level in levels and pid in PARTNERS
                      and (PARTNERS[pid].get("grade"),
                           PARTNERS[pid].get("class")) == pair), None)
    if known is None:
        return table_partner_stats(res_id, level)
    return {"atk": known[0], "def": known[1], "hp": known[2]}


def get_partner_passive_stats(res_id: int, limit_break: int,
                              conditional: bool = False) -> dict:
    """Get passive stat bonuses for a partner card at the given
    limit_break (0=E0 through 4=E4).

    conditional=False (default) reads the "stats" field (unconditional
    passive bonuses); conditional=True reads the "stats_conditional"
    field (conditional/stacking effects at their encoded, usually
    max-stack, value). Both are fully applied to Final stats and the
    score; neither counts toward Have-at-least / Potential 7, which see
    only the Partner's flat class stats -- see the module docstring."""
    partner = get_partner(res_id)
    field = "stats_conditional" if conditional else "stats"
    stats = {}
    for stat_name, values_tuple in partner.get(field, {}).items():
        stats[stat_name] = get_value_for_ego_level(values_tuple, limit_break)
    return stats


# The partner to assume for a combatant, where the account's own pairing
# is not what is wanted: the combatant wears no partner, the account
# lacks it (both `GearOptimizer._build_char_static`), or a calculation
# is made in a vacuum (the default Gear Score presets' reference build,
# `docs/preset_weights.py`). A combatant wearing one is otherwise left
# with it.
#
# Two tables, combatant name -> partner name, which between them name
# every combatant -- `checks/check_unowned_combatants.py` fails on one
# in neither. `PARTNER_EXCEPTIONS` wins where both do. A combatant in
# neither gets `class_partner_passive`, which is only for one released
# after the program was last updated. The launch-time data check
# requires every key to name a combatant and every value a partner, so
# a misspelling cannot quietly drop one.
#
# SIGNATURE_PARTNERS: the partner a 5-star combatant was released with.
SIGNATURE_PARTNERS = {
    # Base-game 5-stars were never released with a partner; the pairing
    # each is implied to have.
    "Hugo": "Tina", "Kayron": "Bria", "Khalipe": "Zeta", "Luke": "Janet",
    "Magna": "Erica", "Mei Lin": "Marianne", "Orlea": "Noel",
    "Renoa": "Kiara", "Rin": "Scarlet", "Veronica": "Marin",
    # Haru is the first 5-star combatant with an official signature
    # partner, and every 5-star since has had one.
    # ADD A NEWLY-RELEASED 5-STAR COMBATANT HERE, with its partner.
    "Adelheid": "Clara", "Arabella": "Licinia", "Chizuru": "Itsuku",
    "Diana": "Sophia", "Fei": "Ruixiang", "Haru": "Asteria",
    "Heidemarie": "Sylvia", "Hilde": "Eunie", "Narja": "Gaya",
    "Nine": "Alcea", "Olga": "Emilie", "Rita": "Ivy", "Sereniel": "Peko",
    "Tenebria": "Aria", "Tiphera": "Tiana", "Yuki": "Westmacott",
    "Rossweisse": "Sig",
    "Blazebell": "Vivian",  # client-based
    "Dahlia": "Edelyn",  # client-based
    "Ethea": "Tonya",  # client-based
}

# PARTNER_EXCEPTIONS: a combatant with no signature partner -- 4-stars
# among them -- and any whose signature pairing is overridden.
PARTNER_EXCEPTIONS = {
    "Amir": "Eishlen", "Anika": "Priscilla", "Beryl": "Solia",
    "Cassius": "Nyx", "Haru": "Scarlet", "Lucas": "Serithea",
    "Maribell": "Eishlen", "Mei Lin": "Scarlet", "Mika": "Nyx",
    "Nia": "Nyx", "Rei": "Nyx", "Renoa": "Janet", "Owen": "Priscilla",
    "Selena": "Marin", "Tressa": "Bria",
}


def assumed_partner(name: str) -> tuple:
    """(res_id, data) of the partner to assume for the combatant `name`:
    `PARTNER_EXCEPTIONS`' where it names one, else `SIGNATURE_PARTNERS`',
    else (None, None)."""
    wanted = PARTNER_EXCEPTIONS.get(name) or SIGNATURE_PARTNERS.get(name)
    for res_id, partner in PARTNERS.items():
        if wanted and isinstance(partner, dict) \
                and partner.get("name") == wanted:
            return res_id, partner
    return None, None


def class_partner_passive(partner_class: str, grade=5,
                          limit_break: int = 0) -> dict:
    """The passive every `grade`-star partner of `partner_class` shares,
    at `limit_break`: each unconditional stat all of them carry at the
    same value. A partner's own extras -- its conditional effects, a
    stat only some carry -- are left out. Empty where the class has no
    partner of that grade.

    At 5 stars it comes to ATK% or DEF% by class. Derived rather than
    written down, so a new partner that breaks the pattern narrows it
    instead of being contradicted by it."""
    shared = None
    for partner in PARTNERS.values():
        if not isinstance(partner, dict) or (
                partner.get("grade"), partner.get("class")) != (
                grade, partner_class):
            continue
        stats = {stat: get_value_for_ego_level(values, limit_break)
                 for stat, values in (partner.get("stats") or {}).items()}
        shared = stats if shared is None else {
            stat: value for stat, value in shared.items()
            if stats.get(stat) == value}
    return shared or {}


def class_partner_stats(partner_class: str, grade, level: int) -> dict:
    """ATK / DEF / HP of a `grade`-star `partner_class` partner at
    `level`, which every such partner shares: `get_partner_stats` for
    one of them, else the table's linear figure."""
    res_id = next((rid for rid, partner in sorted(PARTNERS.items())
                   if isinstance(partner, dict)
                   and (partner.get("grade"), partner.get("class"))
                   == (grade, partner_class)), None)
    if res_id is not None:
        return get_partner_stats(res_id, level)
    base = PARTNER_CLASS_STATS.get((grade, partner_class),
                                   {"atk": 0, "def": 0, "hp": 0})
    return {stat: int(value * level / 60.0) for stat, value in base.items()}


def format_passive_description(res_id: int, limit_break: int) -> str:
    """Format the passive description with values based on limit_break."""
    partner = get_partner(res_id)

    desc = partner.get("passive_desc", "Unknown passive effect.")
    values = partner.get("values", {})

    # Replace each placeholder with the value for this ego level
    for placeholder, values_tuple in values.items():
        current_val = get_value_for_ego_level(values_tuple, limit_break)
        # Format as integer if whole number, otherwise one decimal
        if current_val == int(current_val):
            val_str = str(int(current_val))
        else:
            val_str = f"{current_val:.1f}"
        desc = desc.replace("{" + placeholder + "}", val_str)

    return desc


def get_partner_exploration(res_id: int, limit_break) -> list:
    """[(name, text)]: a partner's Exploration Passives in the game's
    slot order, each in the words it has at `limit_break` -- the last
    step it rose at by then (`game_client.known_exploration_passives`).
    Empty for a partner the client gives none."""
    import game_client
    held = game_client.known_exploration_passives().get(res_id) or ()
    out = []
    for name, _assigned, steps in held:
        at = [text for rise, text in steps if rise <= (limit_break or 0)]
        if at:
            out.append((name, at[-1]))
    return out


def get_partner_passive_info(res_id: int, limit_break: int) -> dict:
    """Get full passive information for display.
    Returns dict with passive_name, formatted description, ego_name,
    ego_cost, ego_desc, and the Exploration Passives (`exploration`)."""
    partner = get_partner(res_id)

    return {
        "passive_name": partner.get("passive_name", "Unknown"),
        "passive_desc": format_passive_description(res_id, limit_break),
        "ego_name": partner.get("ego_name", "Unknown"),
        "ego_cost": partner.get("ego_cost", 0),
        "ego_desc": partner.get("ego_desc", "Unknown effect."),
        "exploration": get_partner_exploration(res_id, limit_break),
    }
