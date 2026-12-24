<!-- audience: claude -->
# Deriving the default Gear Score presets

The shipped presets (`Vribbels/default_settings/presets.json`) weigh each substat for one combatant. They exist to rank fragments: which ones would make a combatant's top builds, and whether a fragment is worth levelling past +3, where the cost jumps. `docs/preset_weights.py` derives them from the Optimizer's own score, so a weight means the same thing for every combatant; the derivation itself is `Vribbels/preset_derivation.py`, which the program runs too (*When the game's rolls move*, below).

## A weight

**One MAX roll of a stat, as the relative gain it gives the score, divided by one max roll of the preset's scaling stat.** The score is the Optimizer's blend, `(1 - h) × D + h × S`, of `core.compute_score_components`' damage term D and shield/heal term S, with `h` the combatant's shield/heal weight. Its relative gain is `(1 - h) × dD/D + h × dS/S`. The roll is added as a pseudo-fragment carrying nothing else, so every layer of the stat formula (`game_formulas.md` §1) applies to it as to a real substat.

- **Max rolls, not average ones**, because the Gear Score divides every roll by its stat's max roll (`_raw_substat_score`). An average roll is a different share of the maximum for each stat, so an average-roll comparison misprices every stat whose minimum-to-maximum ratio differs from the scaling stat's: Extra% and DoT% up, Ego down.
- **The scaling stat reads 1**: DEF% for a DEF scaler or a healer (a shield/heal weight of 50 or more), else ATK% — or DEF% where the preset already reads DEF% 1 over a smaller ATK%. Only the ratios matter: the Gear Score rescales each preset to 0–100 by its own best and worst.
- **What the score cannot price keeps the preset's own weight.** Ego, HP, and any stat worth exactly nothing to the score are tie-breakers the maintainer sets, Ego and DEF ahead of HP, each small enough never to outrank a damage stat.

## The reference build: in a vacuum

A fragment is judged without knowing what the combatant wears now, so the build it is weighed against is a decently built one, the same for every account:

| Part                    | Assumed                                                                              | Why                                                                                                              |
| ----------------------- | ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------- |
| Level                   | 61                                                                                   | Level 62 is difficult to achieve; `LEVEL_BONUS_BY_CLASS`                                                         |
| Partner flat stats      | Their class's 5★ partner (`PARTNER_CLASS_STATS`)                                     | A weaker partner's smaller flat stat is a smaller base for a % roll to multiply, so it moves the flat-to-% ratio |
| Partner passives        | The assumed partner: 5★ and 4.5★ at limit break 0, 4★ at their highest               | `PARTNER_EXCEPTIONS`' where it names one, else `SIGNATURE_PARTNERS`'; a 4.5★ one keeps its passive             |
| Potential nodes 5 and 6 | Maxed                                                                                | A built combatant has them                                                                                       |
| Potential node 7        | Taken, whatever the account's own combatant has                                      | Its growth is part of what a stat buys: Rin's ATK buys CRate                                                     |
| Affinity                | The highest tier of `FRIENDSHIP_BONUSES`                                             | Likewise                                                                                                         |
| Fragment stats          | Their ARCHETYPE's average                                                            | Below                                                                                                            |
| Sets                    | Their own best build's, or the preset's named 4-piece                                | Below                                                                                                            |

**The archetype's average fragment stats** are the mean of the fragment stats of every archetype member's best Optimizer build: substats and main stats, no sets. The build is run on their own settings at level 61, with nothing excluded and the global minimum-level and off-element filters. It uses the Optimizer tab's candidate cut too, the top of each slot by the combatant's assigned preset, so the archetypes lean slightly on the presets being derived: a re-derivation after new presets are written can move them a little. `archetype()` groups by what the settings say a combatant does: ATK DPS, ATK DPS with Extra damage, ATK DPS with DoT, DEF DPS, healers dealing ATK damage, healers. The averages and each member's set bonuses are kept in `Vribbels/default_settings/preset_archetypes.json`, so the weights are reproducible without running the Optimizer, and the program ships them. It holds stats only, never a fragment's id, since it is tracked.

Why archetype averages rather than each combatant's own best build. Both were compared: they agree on every flat and % weight and within about 0.1 on CRate and CDMG for most combatants. Where they part, the best build's crit is lopsided by what the inventory happens to hold — the in-a-vacuum judgement the presets exist for is the archetype's.

**A preset can assume a 4-piece set worn** (`VARIANTS`), the one it is named for or the one that is the combatant's best: Line of Justice's CRate, Conqueror's Aspect's or Orb of Inhibition's CDMG, as `SETS` gives them, at the combatant's effect share. That is what moves CRate against CDMG for those combatants. Where the inventory has no such build, the set is added with Executioner's Tool ×2 (`PAIRED_TWO_PIECE`), and the report says so. `worn` in the archetypes file names the combatants whose stored build has the set: the stored bonuses cannot say, since two 2-piece sets can add as much.

## Presets that are not the combatant's own settings

`VARIANTS` holds each: an override of the Optimizer settings (Beryl's Upgrade deck and the no-Extra builds, Orlea's two skews), the named set, or Maribell's lean. Her shield-scaling build deals damage that only CRate and CDMG move, which nothing in the Optimizer models. So her Shelter Strike preset blends that build's crit gains with the ordinary build's at `unique_lean`, the maintainer's hedge.

## Running it

From the repo root:

    python docs/preset_weights.py            # the derived weights against the current ones
    python docs/preset_weights.py --derive   # re-derive the archetypes (a few minutes), then the above
    python docs/preset_weights.py --check    # would today's archetypes move the weights? records the check
    python docs/preset_weights.py --write    # the derived weights into default_settings/presets.json
    python docs/preset_weights.py --new Blazebell [--like Mika]   # one new combatant's preset
    python docs/preset_weights.py --redo Chizuru   # the presets one combatant already has, or one preset by its full name

**`docs/preset_weights.tsv` mirrors the shipped presets**, one row per preset, every shipped one whether assigned or not, for the maintainer to read and sort. Rows and columns are found by their names, so either may be reordered, and a write keeps the order it finds: `--new`, `--redo` and `--write` update the rows of what they wrote, in place, and append a new one at the end, as does the build for a preset it copies out of the maintainer's settings (`ship_defaults.py`). `zCreate exe.bat` lists in red every way the table and `default_settings/presets.json` disagree (`docs/preset_weights_table.py`): a weight, a missing or extra row, a duplicate, a missing or unknown column. `python docs/preset_weights_table.py --fill` makes the table follow the shipped presets; a row for a preset that no longer ships is left to delete by hand.

The report prints each preset's current and derived weights with the reference build's crit and ATK/DEF, and writes the whole proposal to `_tmp/preset_weights_proposal.json`. **Review it before `--write`**, and read the notes: a synthetic set, a combatant with no build. `--write` touches the shipped defaults only, and records the max rolls it derived with; a player's preset they never edited takes the new weights at their next launch after the release (`settings_architecture.md`, *Startup sync*), and an edited one through Restore Defaults.

**When:** on demand, and once per Galactic Disaster from its part 2. `checks/check_preset_weights.py` fails until `--check` has been run in the season's part 2 or later, because the archetypes follow the game: new sets, new main stats, a change to a roll range all move them. `--check` re-derives, compares, and prints every weight that would move by more than 10%. If any does, re-derive with `--derive` and review.

**When a patch changes one combatant's best sets**, `--redo <combatant>` derives their presets again from the stored archetypes, shows them against the shipped ones and writes them on a yes, every other preset left alone. Where the inventory cannot make the new best build yet, name its 4-piece in `VARIANTS` first.

## A new combatant's preset

`--new <combatant>`, or `docs/preset_weights_new.cmd`, which asks for the name. It derives the one preset from the STORED archetypes, so no other preset moves, and shows it before writing anything:

- **The preset's name** is the one the maintainer's settings assign the combatant, or the combatant's own name where they assign none.
- **Its tie-breakers** (Ego, HP, anything the score prices at nothing) are those of the first preset, by name, of a combatant in the same archetype; `--like <preset>` names another.
- **Its sets** are the combatant's own best build's, which go into the archetypes file's `sets`. Their fragment stats join the averages only at the next `--derive`, so the archetype stays the one every other preset was derived from.
- **Written on a yes**: the preset into `default_settings/presets.json` and a new last row of `preset_weights.tsv`, and the combatant's assignment and Optimizer settings into `character_preset.json` and `optimizer_settings.json` where those lack them, then `defaults_history.json` is rebuilt. An existing preset is refused: `--redo` derives it again, `--write` with the rest.

A combatant `archetype()` puts in a group with no members yet is refused too: run `--derive` first.

## When the game's rolls move

A weight is priced in max rolls, and the program takes the substats' rolls from the game client (`docs/client_data.md`). **Where the client's max rolls are not the ones the shipped presets were derived with**, the program re-works the presets at launch, source run and built exe alike (`preset_derivation.rework`). The ones derived with are `max_rolls` in the archetypes file, which `--write` records. Each weight becomes the shipped one plus what the new rolls move its derivation by, so a hand-set weight moves only by that. No inventory is read: the reference build takes nothing from the account, and `checks/check_preset_weights.py` holds an empty optimizer to the maintainer's.

- Every preset a player never edited takes the re-worked weights (`defaults_sync.presets_follow`), and an edited one keeps its own; Restore Defaults offers it the re-worked ones. Once the rolls are the shipped presets' again, the re-worked copies go back.
- **A source run tells the maintainer** in a startup dialog. Update `STATS` in `game_data/constants.py`, run `--check` and `--write`, and release: the shipped presets then carry the new rolls, and the re-work stops.

## Keeping it in step

- **It runs on the program's own code**: `compute_build_stats`, `compute_score_components`, `optimize`, the partner, potential and level helpers. A change to the formulas, a new stat in `STATS`, new set values reach the weights with nothing to update here. `checks/check_preset_weights.py` derives every preset from the stored archetypes on each run, so a refactor that breaks the tool fails there.
- **A new combatant** needs Optimizer settings, then `--new` (above). A 5★ combatant's release partner goes in `SIGNATURE_PARTNERS` (`game_data/partners.py`); a combatant without one, or whose pairing is overridden, goes in `PARTNER_EXCEPTIONS`. The Optimizer assumes the same one for a combatant a player lacks or has no partner on. A preset with its own assumption goes in `VARIANTS`.
- **A new kind of combatant** — one `archetype()` does not describe — gets its own group, or borrows a neighbour's averages until it has members.

## Outside the model

- **Potential 7 bonuses the score does not price**: a card's, an event's, Weakness Damage (`game_formulas.md` §1, *Potential 7*).
- **Card-level mechanics** the score does not see, like Maribell's shield-scaling card; those are hedges, set by hand in `VARIANTS`.
- **The Optimizer settings themselves**, which were set by eye; `tasks.md` T20 would derive them from a deck.
