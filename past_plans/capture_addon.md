# The capture addon as a file of its own — [IMPLEMENTED] 2026-12-06

All four phases landed. The addon is `Vribbels/capture/addon.py`, read as text and written out as `snapshots/_capture_addon.py` for mitmdump, as before; `manager.py` went from 6,380 lines to 981; `_handle_server_payload` from 1,291 lines to 116, calling 38 `_read_<table>` methods in the order it always read in. Every step was held by a replay of all 158 debug captures (`docs/replay_reference.py --compare`) against a reference taken before it. Not yet seen: a real capture from a built exe (the maintainer's check below).

Kept for the measurements, the order dependencies between the readers, and the decision not to touch `__init__`.

## The problem

The mitmproxy addon was a string. `Vribbels/capture/manager.py` lines 114 to 5495 were `ADDON_TEMPLATE = '''...'''`, and `CaptureManager._generate_addon_script` wrote that string, followed by a block of constants formatted in with an f-string, to `snapshots/_capture_addon.py`, which mitmdump loads with `-s`.

Measured after the 2.7.0 release (2026-11-18):

- 5,370 lines, one class `Addon` with 99 methods, of which `_handle_server_payload` was 1,277 lines and `__init__` 376.
- The literal was not raw, and held 57 backslashes. Some line continuations were written `\\` and some `\`: the single ones were swallowed by the string, so the generated file had those lines joined. It parsed by luck.
- `compileall`, an editor and `grep` by function could not read it. Two checks reached it through the generated script.

The comment above it gave the reason: "works in bundled executables". A frozen build has no source file to copy unless the build ships one, and the bat already shipped data files.

## Constraints

- **The addon runs inside mitmdump's Python, not the program's.** It may import the standard library and `zstandard`, and nothing from `Vribbels/`. Whatever it needs from the program is written into the generated script.
- **The generated script must not change by a byte in the move.** That is what made the move safe to make.
- **The frozen build must find the file.** `_MEIPASS` is read-only; the generated script still goes to the snapshots folder.
- The tools and checks that reach the addon through `_generate_addon_script` or the replay built on it keep that entry point.

## What was done

1. **The move** (f62e612). `addon.py` is the template's EVALUATED string, so every backslash resolved as the generated file always had it; the generated script was byte for byte the one before, with and without `VRIBBELS_DEV` and debug mode. `manager.py` reads it beside itself from source and under `_MEIPASS/capture/` frozen; `zCreate exe.bat` ships it with `--add-data "capture\addon.py;capture"`, and `check_addon_template` holds that line, the addon's imports and the compile. The tidy-up was its own commit (0437e69): twelve pairs of joined lines got their breaks back, 158 of 158 captures replaying as before.
2. **The replay reference.** `docs/replay_reference.py` replays every debug capture, loose and archived, seeded, into a scratch folder and records per capture a hash of the final snapshot without `capture_time`, of the Capture Log lines, and of the Gacha, Chaos and base-stat stores. The reference is in the ignored `_tmp/`. A full compare takes minutes with `--jobs 8`, so it is run by hand, not by `run_all.py`.
3. **The split.** Each `if "<key>" in data` family of `_handle_server_payload` became a method named for its table, called from the same place in the same order. The split was made mechanically from a list of line ranges (below), so each method's body is the section's text; each cumulative prefix of the list (the first section moved, then the first two, ...) was replayed against the reference, all 38 clean. Then the two comments the split had left beside the wrong code were moved, the calls set in one block with the dependencies named above them, and the full compare run once more.
4. **Archive.** This file; `_tmp/audit_probes/addon_sweep.py`, which read the template, deleted. `manager.py` reached 981 lines when the DNS flush moved beside the hosts-file edits it serves (`capture/hosts.flush_dns`).

## The sections

Line ranges are in `addon.py` as of 6f88c8a, the commit before the split. Where a section hands a value to a later one, the method returns it.

| Lines | Method | Hands on |
| --- | --- | --- |
| 1211–1224 | `_read_piece_requests` | `pending_unequip_info` to `_read_fragments` |
| 1226–1232 | `_read_coffee` | |
| 1234–1250 | `_read_trial_claim` | |
| 1252–1279 | `_read_fragments` | |
| 1281–1309 | `_read_inventory` | |
| 1311–1360 | `_read_roster` | |
| 1362–1376 | `_read_event_schedules` | |
| 1378–1388 | `_read_char_visits` | |
| 1390–1434 | `_read_holdings` | |
| 1445–1518 | `_read_run_rewards` | `asked` to `_read_story_episodes` |
| 1520–1554 | `_read_tasks` | |
| 1555–1573 | `_read_offensive_board` | |
| 1574–1585 | `_read_trials` | |
| 1586–1603 | `_read_season_rewards` | |
| 1604–1665 | `_read_event_tables` | |
| 1666–1685 | `_read_login_tables` | |
| 1686–1718 | `_read_trauma_codes` | |
| 1719–1731 | `_read_story_stars` | |
| 1732–1746 | `_read_free_rescues` | |
| 1747–1773 | `_read_story_episodes` | |
| 1774–1807 | `_read_attendance` | |
| 1808–1838 | `_read_event_rewards` | |
| 1839–1860 | `_read_overclock` | |
| 1861–1882 | `_read_check_in` | |
| 1883–1948 | `_read_missions` | |
| 1950–1970 | `_read_stage_limits` | |
| 1972–1992 | `_read_currencies` | |
| 1994–2015 | `_read_issued_limits` | |
| 2017–2044 | `_read_town` | |
| 2046–2061 | `_read_basin` | |
| 2063–2088 | `_read_shops` | |
| 2090–2139 | `_read_rift_scores` | |
| 2140–2188 | `_read_rift_tops` | |
| 2189–2232 | `_read_sortie_ranking` | |
| 2233–2305 | `_read_offensive_standing` | |
| 2306–2387 | `_read_lifetime` | |
| 2388–2412 | `_read_sortie_ladders` | |
| 2414–2437 | `_read_disaster_seasons` | |

What stayed in the handler: the debug log, the account check, the `_note_*` calls that read every reply, `_apply_pull_rewards` (between `_read_holdings` and `_read_run_rewards`) and the tail (`_note_challenges`, `_note_multiplay`, `_note_counseling`, the Gacha History merge).

**Order dependencies**, where a reader uses what an earlier one set: `_read_trial_claim` before `_read_trials`; `_read_char_visits` before `_read_town`; `_read_tasks` before `_read_missions`; `_read_login_tables` before `_read_trauma_codes`, `_read_story_stars` and `_read_story_episodes`; `_read_attendance` before `_read_check_in`; `_read_basin` before `_read_lifetime`. None of the moves needed two sections' order to change.

## After

| | before the split | after |
| --- | ---: | ---: |
| `addon.py` lines | 5,455 | 5,565 |
| `Addon` methods | 100 | 138 |
| `_handle_server_payload` | 1,291 | 116 |
| methods over 150 lines | 5 | 4 |

The four over 150 are `__init__` (380), `_note_chaos` (174), `_save_data` (160) and `_track_client_request` (155). **`__init__` was left alone**: the plan allowed splitting its state only where a grouping fell out naturally (the caches one `_read_*` method owns), and no such grouping was looked for in this pass. The other three are about the limit and none is a dispatcher.

## Waiting on the maintainer

- A real capture, from source and from a built exe: Start Capture, log in, a `Saved:` line appears. Nothing headless exercises the frozen build's file lookup end to end.
