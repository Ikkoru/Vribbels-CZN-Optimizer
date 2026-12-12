<!-- audience: claude -->
# Chaos Zero Nightmare — Game Formula Reference

Canonical reference for the in-game formulas the optimizer scores with. Whenever code refers to "the damage formula" or "the shield/heal formula", it means the formulas here.

**If in-game math is observed to disagree with this file, FIX THIS FILE FIRST**, then propagate into `optimizer.py` / `memory_fragment.py` / `characters.py`.

## 1. Final stat layered formulas

In `optimizer.calculate_build_stats`.

```
Final ATK = ((Base_ATK + Partner_ATK)
             × (1 + Fragment_ATK% + Potential_ATK%)
             + Fragment_FLAT_ATK + Affinity_FLAT_ATK)
            × (1 + Partner_ATK% + Equipment_ATK%)
            + Equipment_FLAT_ATK

Final DEF = ((Base_DEF + Partner_DEF)
             × (1 + Fragment_DEF% + Potential_DEF%)
             + Fragment_FLAT_DEF + Affinity_FLAT_DEF)
            × (1 + Partner_DEF% + Equipment_DEF%)
            + Equipment_FLAT_DEF

Final HP  = ((Base_HP + Partner_HP)
             × (1 + Fragment_HP% + Potential_HP%)
             + Fragment_FLAT_HP + Affinity_FLAT_HP)
            × (1 + Partner_HP% + Equipment_HP%)
            + Equipment_FLAT_HP

Final_CRate = Base_CRate + Sum(CRate_contributions)  # base default = 3
Final_CDmg  = Base_CDmg + Sum(CDmg_contributions)    # base default = 125
```

| Source              | Contributes                                                                        |
| ------------------- | ---------------------------------------------------------------------------------- |
| **Base**            | Character's base stat at the chosen level (`CHARACTERS[res_id]`)                    |
| **Partner_X**       | Partner card's class/rarity flat stat at the partner's level                        |
| **Partner_X%**      | Partner card's passive % bonus (by limit break level)                               |
| **Fragment_X%**     | Sum of substat + main-stat % across all 6 equipped fragments                        |
| **Fragment_FLAT_X** | Sum of substat + main-stat flat across all 6 equipped fragments                     |
| **Potential_X%**    | Nodes 50 / 60 — the `node_50`/`node_60` fields in characters.py — and node 7's ATK%/DEF% (*Potential 7* below) |
| **Affinity_FLAT_X** | Affinity bonuses (`FRIENDSHIP_BONUSES`) at the level `friendship_exp` reaches (`constants.affinity_level`), not at the rewards claimed: the server's sheets follow the level |
| **Equipment_X**     | Constant: a level-5 Legendary piece per slot (`EQUIPMENT_*` in `optimizer.py`). In game, the saved deck's in regular modes and what the run finds in Chaos and Sortie |
| **Set bonuses**     | See §5 — three different landing places depending on `type` and `stat`              |

**Where the account cannot say, the Optimizer assumes** (`_assume_unowned` and `_assume_partner` in `optimizer.py`, figures beside `UNOWNED_AFFINITY`):

- **Partner**, for a combatant wearing none or one the account lacks: `assumed_partner` -- `PARTNER_EXCEPTIONS`' where it names one, else `SIGNATURE_PARTNERS`' -- at the level cap and limit break 0. A combatant neither table names gets its class's 5★ flat stats and the passive every 5★ partner of that class shares (`class_partner_passive`), without any one partner's extras.
- **Potential**, for a combatant the account lacks: nodes 50 and 60 at their maximum, and node 7 taken, worked out from the build as for anyone.
- **Affinity**, likewise: `UNOWNED_AFFINITY`.

### Against the server's sheet

Every battle's entry states this formula's layers for each combatant (`capture_pipeline.md`, *The stat sheet a battle's entry carries*). `base_stats_store.formula_gaps` runs the program's formula over every build the capture filed, with the sheet's own base and partner flats, and `checks/check_base_stats_on_wire.py` fails on any layer it does not reproduce. The sheet says four things the formula above does not:

- **The server rounds as it goes**: the inner flat to a whole number, then the inner value half up, then the final. Final = round(round(inner) × (1 + outer %)). The program keeps the fractions, so the two part by less than a point.
- **The Potential 7 check reads that rounded inner value** (`potential_base_status`): Partner flats in, Partner passives and Equipment out, which is what the program's `_inner_*` values model (§8). In a Sortie it carries the week's buff and the Sortie's own loadout.
- **The entered sheet has no Equipment.** The in-run sheet adds each piece's flat after everything else, the outer % included, which is where `EQUIPMENT_FLAT_*` sits; a piece's effect can add more (`capture_pipeline.md`, *Battle kinds on the wire*).
- **A Potential 7 bonus is on the sheet once its check passes**, except one that lands at the start of battle (*Potential 7* below).

### The potential tree

Ten nodes, and **the numbering on the wire does not match the numbering in the game.** The program keeps all ten and shows all ten; nodes 5 and 6 feed the stat formulas for every combatant, and node 7 where its bonus is a stat (*Potential 7* below).

| In game  | On the wire | Max level | What it does                                                  | Reaches Final stats? |
| -------- | ----------- | --------- | ------------------------------------------------------------- | -------------------- |
| Node 1   | `10`        | 1         | A random Rare Signature Card on entering Chaos                | no                   |
| Node 2   | `20`        | 10        | Basic Card base effect, +2%/level                             | no                   |
| Node 3   | `30`        | 10        | Neutral Card base effect, +2%/level                           | no                   |
| Node 3.1 | `31`        | 1         | Improves some Basic Cards, uniquely per character             | no                   |
| Node 4   | `40`        | 10        | Signature Card base effect, +2%/level                         | no                   |
| Node 5   | `50`        | 5         | One stat, per `POTENTIAL_STAT_VALUES`                         | **yes**              |
| Node 5.1 | `51`        | 1         | Improves some Basic Cards (Tiphera: her Archetype cards)      | no                   |
| Node 5.2 | `52`        | 1         | +25% chance of a Divine Epiphany appearing                    | no                   |
| Node 6   | `60`        | 5         | One stat, per `POTENTIAL_STAT_VALUES`                         | **yes**              |
| Node 7   | `70`        | 1         | A bonus per character, gated on a stat check                  | where it is a stat   |

Max levels total **45**, which is what the Combatants tab's `Nodes` column counts against. It is summed from `POTENTIAL_NODES` rather than stated, so this table and that one cannot drift apart on it.

`CharacterInfo.potential_nodes` holds every node's level; `potential_50_level` / `potential_60_level` repeat the two STAT nodes as their own fields, because the scoring path reads them per combo and that loop is not the place for a dict lookup. `characters.py` stores a stat for `node_50` and `node_60` only, and node 7's effects live in `game_data/potential_7.py`. That is deliberate, not an oversight: the card-effect nodes change card magnitudes, which the build score does not model, so they are displayed and not scored.

`POTENTIAL_NODES` in `game_data/characters.py` is the one list carrying the display order, both numberings, the maxima and the per-node descriptions. The descriptions live there rather than here on purpose: a second copy of a string the UI already shows is what goes stale.

- **Node 4 is not a stat node**, despite sitting between two that are. Its levels run to 10 while `POTENTIAL_STAT_VALUES` holds five tiers and `get_potential_stat_bonus` rejects `level > 5`, so treating it as one silently returns zero.
- **Node 7 is the only other node that can move a stat** -- see below.

Per-level magnitudes are `POTENTIAL_STAT_VALUES`: 1.6/level for ATK%/DEF%/HP%, 2.0 for CRate, 2.4 for CDmg.

### Potential 7

Each combatant's is in `game_data/potential_7.py`, whose docstring owns the data's shape. An effect is a bonus, a check on one stat, and optionally growth past the check. Every rule here was read off the server's sheets (`checks/check_base_stats_on_wire.py` holds them):

```
bonus = 0                                              if check < T
      = X + min(Z, Y × (check − T) / S)                if check ≥ T    ← growth: +Y per S above T, Z at most
```

- **The check reads the value before any Potential 7 bonus** -- the Have-at-least value (§8), as the server states it: the inner ATK/DEF/HP rounded half up, the percentages as they sum. Rita's +10% ATK at 800 is on her sheet at 902 and absent at 755, where it would have carried her past 800.
- **The figures are the game client's effect data**, which the server follows where a node's own text says otherwise: Tenebria's and Sereniel's, settled by a battle (`client_data.md`, *What it was held against*).
- **A threshold is met at its own value.** The texts say "or higher".
- **Growth is continuous, not stepped**: 324 DEF against 300, +2 per 10, gives +4.8.
- **Where a bonus lands**: ATK% and DEF% in the inner %, beside nodes 5 and 6; CRate, CDmg and Extra DMG% on the final stat; attribute damage in the element multiplier (§7), beside the fragments' element main stat.
- **A start-of-battle bonus is not on the entered sheet**: Orlea's +6% CRate and Tiphera's +10% CDmg, each given to every ally when the battle starts. The score counts it all the same, since "allies" includes the combatant.
- **Not priced**, though their thresholds still fill the Have-at-least minimums (the Optimizer's `Fill in Potential 7 values:` buttons, `Minimum` to where a check switches on and `Full Effect` to where it tops out):
  - a bonus to one card's damage, shield or heal, since which deck a player takes into a battle cannot be known;
  - Cassius' Quest triggers;
  - Mei Lin's Weakness Damage, since the score has no weakness term.
- **A Sortie grants every Potential 7 in full**, met or not. The score is for regular modes and does not model it.
- It applies only where node 70 is taken. The Have-at-least gate and the Pot7 rows keep the values without it.

## 2. A fragment: main stat, rarity, levels and substats

A slot accepts a main stat only from its own set, and each main stat has one value per upgrade level, topping out at a ceiling fixed per stat.

Both are in `game_data/constants.py`: `SLOT_MAIN_STATS` says which stats a slot can carry, the game client's options replacing it at launch (`client_data.md`), and `MAIN_STAT_VALUES` gives each `(slot, stat)` pair its max-level Legendary ceiling as the game draws it. **The game draws a main stat rounded**, and the capture carries it whole: a Legendary's HP main is 20 plus 3.33 a level, 36.65 at level 5, drawn as 37. The optimizer never reads either for scoring — it takes `fragment.main_stat.value` from captured data. `SLOT_MAIN_STATS` drives the Memory Fragments tab's main-stat filter; `MAIN_STAT_VALUES` is reference, held to the client by `checks/check_client_overlay.py`.

### Rarity, levels and substats

Memory Fragments come in three of the game's five rarity tiers — Mythic and Normal exist but not for MFs.

| Rarity    | Colour | Program tier | Substats at level 0 | Max level |
| --------- | ------ | -----------: | ------------------: | --------: |
| Legendary | Gold   | 4            | 3                   | 5         |
| Rare      | Blue   | 3            | 2                   | 4         |
| Uncommon  | Green  | 2            | 1                   | 3         |

**A level-up ADDS a new substat while the fragment has fewer than four**; once it has four, each further level-up rolls into an existing one. Every rarity therefore lands on exactly 4 substats at max level. There is **no per-substat cap** — one substat can absorb every remaining roll.

**A new substat is drawn by weight, not alike.** The game client gives each substat a weight (`piece_option`'s `ratio`, held as `constants.SUBSTAT_DRAW`). An added substat is drawn among the stats the fragment can still gain, neither its main nor one it holds, each in proportion to its weight. That reading is the client's data, not a measurement: an inventory holds only the fragments that were kept. A level-up into an existing substat lands on each of the four alike. The Average and Likely Potential follow both (`models/memory_fragment.py`).

Visible in captured data: a piece's `stat_list` holds `1 + starting_substats + level` entries.

### What levelling costs

Each level-up takes Units and Particles of Memory, and from level 3 on Cores of Memory too (`piece_reinforce`, shipped as `FRAGMENT_STATS`' `costs`). The Memory Fragments tab's rows under Main Stats add up the Units alone, by `fragment_costs.py`:

- **Every fragment held to level 3**, whatever the tab's filters show, Uncommon included. One that tops out below 3 stops at its top.
- **Then the Cores held**, spent where they max the most fragments: the fragments needing fewest first, so one already at level 4 before one at 3, and a fragment under 3 counting as at 3.
- **What is left short of a whole fragment goes on single levels**, as far as any level can take it. A Core no level can use is left over.

The second row is the Units held less that sum. A shortfall reads in x6 runs of Growth - Unit - Difficulty 10, rounded up: a run is six drops, each paying the middle of `drop_item_grade`'s `drop_min_count` and `drop_max_count` for that stage, which are equal. An Overclock's doubled runs are not counted.

## 3. Damage formulas

A character is ATK-scaling or DEF-scaling. The **ATK/DEF Split** slider exists for hybrid kits where part of the damage uses each.

### 3.1 ATK scaling

```
Final ATK Damage =
    Final_Card_Multiplier
    × Final_ATK
    × 0.35
    × (1 + Element_DMG%)
    × (1 + Mechanic_DMG%)
    × Enemy_Defense_Multiplier
    × (1 + Crit_DMG_bonus)   [only on crit hits]
```

### 3.2 DEF scaling

```
Final DEF Damage =
    Final_Card_Multiplier
    × ((Final_ATK × 0.3) + (Final_DEF × 2.1))
    × 0.35
    × (1 + Element_DMG%)
    × (1 + Mechanic_DMG%)
    × Enemy_Defense_Multiplier
    × (1 + Crit_DMG_bonus)   [only on crit hits]
```

- `Mechanic_DMG%` is **Extra DMG%** for Extra DMG and **DoT%** for every damage-over-time type. Extra DMG and all DoT types always use the ATK-scaling formula regardless of the character's split. The DoT types do NOT share the rest of the formula — see §3.4.
- `Crit_DMG_bonus = (Final_CDmg - 100) / 100`, so CDmg=125 is a 1.25 crit multiplier. Max CRate is 100%.
- `Enemy_Defense_Multiplier`, `0.35` and similar are the same for every build → safe to drop from optimizer comparison.

### 3.3 Final Card Multiplier (damage)

```
Final_Card_Multiplier_DMG =
    ((Base_Multiplier + Base_Additive_Potential) × (1 + Multiplicative_Potential))
    × (1 + Multiplicative_Buffs)
    + Additive_Buffs)
    × (1 + Element_Advantage_Multiplier)
    × (1 + Vulnerable_Multiplier)
    × (1 - Enemy_Damage_Reductions)
    × (1 - Weakness_Multiplier)
```

- `Base_Multiplier` ≈ the user's **Average Card DMG%** setting (100% = the card does normal damage).
- `Base_Additive_Potential`, `Multiplicative_Potential` — character potential/talent values not tied to gear; **treated as 0**, the user is expected to fold them into Average Card DMG%.
- `Multiplicative_Buffs` — **Average Multiplicative Buff%** plus conditional-set `DMG multi`, each weighted by its own set's share.
- `Additive_Buffs` — **Average Additive Buff%** plus conditional-set `DMG add`, likewise weighted.
- The terms after `+ Additive_Buffs` (Element Advantage, Vulnerable, Enemy Damage Reductions, Weakness) are constant across builds → safe to drop.

**Convention:** "Multiplicative Buffs" is the raw bonus fraction (0.2 for +20%), so the multiplier uses `× (1 + Multiplicative Buffs)`. Buffs do NOT apply to shields/heals at all — see §4.2.

### 3.4 Damage-over-time types

Three, and they do NOT share a formula. All scale off ATK and are improved by DoT% and Element DMG%; they differ on crit and buffs.

|                          | Agony  | Fracture     | Scorched     |
| ------------------------ | ------ | ------------ | ------------ |
| Scales off               | ATK    | ATK          | ATK          |
| Improved by DoT%         | yes    | yes          | yes          |
| Improved by Element DMG% | yes    | yes          | yes          |
| Can crit                 | yes    | yes          | yes          |
| Affected by buffs        | **no** | general only | general only |

Agony is what the settings key `dot_pct` names. Fracture and Scorched are mechanically identical, so the optimizer gives them ONE share between them; the slider is labelled `Fracture` and its caption names both.

"Buffs" here means everything in the damage card multiplier beyond `Base_Multiplier`. Agony takes none of them, so a conditional set dialled up for its `DMG multi` does not lift the Agony portion of a build's score — the one build-dependent consequence, and why it changes ranking rather than just scale.

**Agony keeps `Base_Multiplier` and crit.** Only the buff terms are removed, so the one thing separating it from Fracture is the card multiplier: `base_multiplier` where the others take the full one. Scaling it by anything further inflates it against the other types by exactly that factor.

**Where the shares come from.** The Important Settings shares are read off the combatant's **DECK**, not off damage numbers: add up the DMG% of each source over a turn — cards, Extra Attacks, DoT procs — and take each type's fraction. Only a deck change moves them, where a reading taken from damage numbers moves on every gear change.

That makes each share a fraction of base coefficients, before ATK, crit, buffs and the mechanic multipliers. So each type's term must carry its own full multiplier stack, `(1 + DoT%)` and `(1 + Extra%)` included — not double-counted, because the share never contained them. A combatant declaring 50% Agony is saying half their raw coefficient output is Agony, not half their damage.

**The program does not distinguish general buffs from card-only buffs.** In game, Fracture and Scorched take general buffs but not card-only ones. The Average Buff% settings are read as GENERAL throughout, which overstates the Fracture share for a combatant whose buffs are card-only. Splitting the two is parked as `tasks.md` T16.

## 4. Shield and Heal formulas

### 4.1 Final shield/heal value

```
Shield_Heal =
    (Base_DEF + (Shield_Heal_DEF - Base_DEF) × 0.5)
    × 0.3
    × Final_Card_Multiplier_Shield_Heal
```

Equivalently `(Base_DEF + Shield_Heal_DEF) / 2 × 0.3 × card_mult`.

`Shield_Heal_DEF` is Final DEF with **Partner's flat DEF pulled out of the inner multiplier** — that is the only difference. Potential DEF% is still included.

```
Shield_Heal_DEF_inner =
    Base_DEF × (1 + Fragment_DEF% + Potential_DEF%)
    + Partner_FLAT_DEF          ← additive, NOT inside the multiplier
    + Fragment_FLAT_DEF
    + Affinity_FLAT_DEF

Shield_Heal_DEF = Shield_Heal_DEF_inner
             × (1 + Partner_DEF% + Equipment_DEF%)
             + Equipment_FLAT_DEF
```

### 4.2 Final Card Multiplier (shield/heal)

```
Final_Card_Multiplier_Shield_Heal =
    ((Base_Multiplier + Base_Additive_Potential) × (1 + Multiplicative_Potential))
    × (1 - Impair_Penalty)
```

**Multiplicative_Buffs and Additive_Buffs do NOT apply to shields or heals** (verified in game) — the key difference from the damage card multiplier. `Impair_Penalty` applies only to shielding and depends on enemy state; **treated as 0**.

**Optimizer note:** with buffs excluded, no remaining term depends on gear, so the whole shield/heal card multiplier is constant across builds and the optimizer drops it. The score's shield/heal term is the §4.1 stat expression with no card multiplier attached.

## 5. Set effects in optimizer math

`sets.py` marks each set with `type` and a numeric `value`. A set with more than one bonus lists them as `effects`, each its own `stat` and `value`, in place of the one pair. Every bonus lands as one set's would, under the set's `type` and, where conditional, its one effect share (`sets.set_effects`).

| `type`          | Where the value lands                                                                                                                                                                                        |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `unconditional` | Adds into Final ATK/DEF/HP/CRate/CDmg via the Fragment buckets — exactly like a sub/main stat. Always applies, no share gating.                                                                               |
| `conditional`   | Gated by that set's **effect-share spinbox** in Set Configuration (0–100 per character: what percent of this combatant's damage the effect affects). At 0 (the default) it contributes nothing, but the set still counts for set-locking. |

Within `conditional`, the `stat` field decides where the value goes:

| Set `stat`  | Where it lands                                                                                        |
| ----------- | ----------------------------------------------------------------------------------------------------- |
| `DMG multi` | `Multiplicative_Buffs` in the **damage** card multiplier (× share). NOT the shield/heal multiplier.    |
| `DMG add`   | `Additive_Buffs` in the **damage** card multiplier (× share). NOT the shield/heal multiplier.          |
| `Crit DMG`  | Final_CDmg (× share)                                                                                  |
| `Crit Rate` | Final_CRate (× share, capped so total CRate ≤ 100%)                                                   |

Why DMG multi / DMG add are damage-only: Seth's Scarab would technically buff Basic Shield and Heal cards too, but those aren't used in practice, so the only observable effect is on damage.

Each conditional set's share is the spinbox beside its checkbox, persisted per character (`set_effect_pcts` in optimizer_settings.json; absent id = 0). The Set Configuration checkboxes control which sets are considered at all.

### Set stat name → program name mapping

`sets.py` spells the crit stats as the game does, `Crit DMG` and `Crit Rate`, where the program says `CDmg` and `CRate`. The mapping is `SET_STAT_NAME_MAP` in `game_data/sets.py`, re-exported from `optimizer/core.py` for callers that have always imported it from there. `DMG multi` and `DMG add` are `SET_CARD_MULT_STATS`, accumulators of the sets' alone, above.

## 6. Endgame stat benchmarks

"High but not max", for sanity-checking optimizer output.

| Stat        | ATK-based | DEF-based | Support |
| ----------- | --------- | --------- | ------- |
| Final ATK   | 1020      | 530       | –       |
| Final DEF   | 200       | 450       | –       |
| Final HP    | 600       | 600       | –       |
| Final CRate | 60%       | 60%       | –       |
| Final CDmg  | 210%      | 210%      | –       |
| Final Ego   | 5         | 5         | 60      |

## 7. Element handling

Element DMG% applies as `× (1 + Element_DMG%)` in both damage formulas: the fragments' element main stat plus node 7's attribute damage (§1, *Potential 7*). The element is `CHARACTERS[res_id]["attribute"]` — Passion / Order / Justice / Void / Instinct.

For `attribute == "Unknown"` the optimizer shows an **Element override dropdown** in Important Settings; the pick is treated as that character's attribute. Once the character is added to `CHARACTERS` with a real attribute the override is silently ignored.

The optimizer treats **all of a character's damage as their element** — there is no per-card element split.

## 8. Optimizer scoring

```
damage_score = (
    normal_share   × atk_formula_damage   ← (1 - extra_share - agony_share - fracture_share)
                   × (1 - def_split_share) ← × (1 - atk_def_split / 100)
  + normal_share   × def_formula_damage   ← × (atk_def_split / 100)
  + extra_share    × atk_formula_damage × (1 + extra_dmg_pct/100)
  + fracture_share × atk_formula_damage × (1 + dot_dmg_pct/100)
  + agony_share    × agony_formula      × (1 + dot_dmg_pct/100)
)

# Both formulas share many constants. With constants dropped:
atk_formula = card_mult × Final_ATK × (1 + element_dmg_pct/100) × crit_modifier
def_formula = card_mult × (Final_ATK × 0.3 + Final_DEF × 2.1) × (1 + element_dmg_pct/100) × crit_modifier

# Agony crits but takes no buffs, so it uses base_multiplier where the
# others use the full card multiplier and is otherwise the ATK formula.
agony_formula = base_multiplier × Final_ATK × (1 + element_dmg_pct/100) × crit_modifier

crit_modifier = 1 + min(1.0, Final_CRate/100) × max(0, (Final_CDmg - 100)/100)

shield_heal_score = (Base_DEF + (Shield_Heal_DEF - Base_DEF) × 0.5) × 0.3 × card_mult_shield_heal

heal_share = shielding_healing_weight / 100   ← from "How much value..." slider
```

### Score blend (percent-normalized)

The damage and shield/heal terms are not commensurable, so the score blends each as a fraction of a reference rather than adding raw magnitudes:

```
D = damage_score / buff_baseline     ← normalized damage term
S = shield_heal_score                ← shield/heal term (no card mult)

buff_baseline = base_multiplier × (1 + avg_mult_buff) + avg_add_buff

score = (1 - heal_share) × (D / D_ref) + heal_share × (S / S_ref)
```

`buff_baseline` divides out the user's external-buff assumptions so D reflects build quality. It is a per-run constant, so it never changes ranking.

**Two reference regimes, by design:**

- **Enumeration / trimming** uses TRIM references, a per-run constant divisor pair fixed before enumeration, so the in-flight trim and the deterministic tie-break stay valid and the parallel path stays byte-identical to sequential. They are read off two coordinate ascents from the greedy build (the top candidate in each slot): slot by slot in `SLOT_ORDER`, the candidate that maximises D with the other five fixed (ties to the lower fragment id), repeated until a pass changes nothing or for 6 passes; the same for S. Only builds that pass the set rule and Have at Least count. `D_ref`/`S_ref` are the largest D and S those ascents reached. The trim keeps `max_results × HEADROOM` builds (`HEADROOM` = 10), cutting back to that whenever the list passes twice it. These refs only decide which builds survive trimming, never the displayed number.
- **Display** uses RUN-MAX references: `D_ref`/`S_ref` are the largest D and S of EVERY scored build in the run, trimmed or not (each worker keeps the two maxima of its share; the parent takes their max). The pool is re-blended against them and re-sorted, cut to `max_results`, then the column is rescaled (÷ top, × 100) so **the top row reads 100** at any slider position (order-preserving).
- **The list is certified exact.** With `t` the lowest trim score kept and `r = max(D_trim / D_max, S_trim / S_max)`, a trimmed build's display score is at most `t × r + SUBSTAT_TIEBREAK`. If that is below the display score of the `max_results`-th build kept, no trimmed build belongs in the list. Otherwise the run enumerates again with the run-max refs as the trim refs, so the trim blend IS the display blend and its top `max_results` is the list. `last_optimize_stats["reranked"]` says which happened. A run that keeps every build it scores is exact without either.

`reblend_results_for_display` re-blends a cached list against that list's own maxima: it has no run to read the run-wide ones from.

Implementation: `core.compute_score_components` (D, S), `core.trim_blend` (trim refs), `core.build_trim_refs`, `core.display_blend`, `core.trimmed_bound` and the post-merge certificate and rescale in `optimizer.optimize`. `core.compute_score` keeps a legacy scalar `(1-h)·D + h·S` for callers outside the optimizer; `optimizer.reblend_results_for_display` re-applies the display blend when a cached results list is re-mapped after an equip/upgrade.

### Substat tiebreaker

The blend above prices damage, shielding and healing and nothing else, so a substat that feeds none of them — Ego, HP on a pure-ATK build — is worth exactly zero to it. Two builds identical in damage rank in fragment-id order however much or little of those they carry.

A last term gives them a price that cannot buy the ranking:

```
raw(fragment) = Σ over substats of (value / max_roll) × weight × 10   ← _raw_substat_score, the Gear Score's own sum
T             = Σ over the build's six fragments of raw(fragment) / T_ref
T_ref         = 6 × the largest raw() among this run's candidates       ← per-run constant, so T ∈ [0, 1]

score = blend + SUBSTAT_TIEBREAK × T
```

`weight` is the character's assigned preset's Gear Score weight for that stat, 1.0 where the preset names none. So the term reads the substats through the same weights the Gear Score column does, and a stat weighted 0 contributes nothing.

**`SUBSTAT_TIEBREAK` bounds the whole term**: `T ≤ 1`, so the term is at most `SUBSTAT_TIEBREAK` and **any build ahead on the blend by more than that stays ahead**. It orders builds the blend cannot separate and nothing else. `checks/check_optimizer_parity.py` holds that bound.

`T_ref` is a per-run constant like `D_ref`/`S_ref`, so the term is parallel-safe on the same argument. It rides in `stats["_T"]` beside `_D`/`_S`, which is what lets `reblend_results_for_display` reproduce a run's score without the candidate lists.

### Hard constraint: "Have at least this much"

Eight per-character minimums (ATK, DEF, HP, Ego, CRate, CDmg, Extra%, DoT%), all HARD: builds missing ANY are excluded. If no combination satisfies them the optimizer returns an empty list and the UI must surface that.

They exist mainly to help meet the in-game **Potential 7** stat requirements, so **the comparison values mirror what those in-game checks can see**. Potential 7 ignores ALL Partner passive bonuses (unconditional and conditional alike), all Equipment contributions, conditional set procs and its own bonus, but DOES see the Partner's flat class stats. The optimizer SCORE still models every excluded source; only the Have-at-least gate and the Potential 7 display rows ignore them. The score also prices node 7 itself, so it meets a threshold where that is worth the stats without a minimum asking it to.

- **ATK / DEF / HP** compare against the build's INNER value: `(Base + Partner flat) × (1 + Fragment% + Potential%) + Fragment flat + Affinity flat` — no outer `(1 + Partner% + Equipment%)`, no Equipment flat.
- **CRate / CDmg** compare against the final value minus conditional set contributions and minus all partner passives (both `stats` and `stats_conditional` in `partners.py`).
- **Ego, Extra%, DoT%** compare against the final value minus all partner passives.

None compares raw substat sums.

### Per-character settings persistence

`settings/optimizer_settings.json`, keyed by `res_id` (string form). Each entry holds that character's slider/spinbox/checkbox state. New characters get a default entry on first appearance, and renames don't lose data because the key is the res_id.
