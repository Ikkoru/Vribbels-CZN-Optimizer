#!/usr/bin/env python3
"""Run every check. Exit 1 if any of them found something.

    python checks/run_all.py            fast checks; parity runs on a
                                        synthetic inventory
    python checks/run_all.py --full     parity runs the newest snapshot,
                                        each combatant on its real
                                        settings (hours, not seconds)
    python checks/run_all.py --list     names only, run nothing
    python checks/run_all.py check_x ...  only the checks named, by module
                                        (`check_` may be left off)

A check either passes, fails with reasons, or SKIPS with a reason --
skipping is what happens on a fresh clone with no captured snapshot, and
is not an error.
"""

import argparse
import gc
import multiprocessing
import os
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Rule names carry arrows, and this prints them. A Windows console
# on a cp932 / cp949 / cp1252 codepage cannot encode those, and the
# failure lands as a UnicodeEncodeError from print() -- reporting the
# checker as broken when the check itself worked fine.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

from checks._harness import Skip, pending_timers, take_notes  # noqa: E402
from checks import (                                    # noqa: E402
    check_addon_template,
    check_build_output,
    check_exe_contents,
    check_adopt_exe_data,
    check_archive,
    check_audit_states,
    check_bmp_glyphs,
    check_breakdown_reconciles,
    check_capital_band,
    check_certificate_removal,
    check_capture_banners,
    check_capture_batching,
    check_capture_coffee,
    check_capture_always_on,
    check_capture_ends_cleanly,
    check_hosts_file,
    check_login_hold,
    check_error_log,
    check_capture_event_state,
    check_capture_history,
    check_capture_chaos_runs,
    check_base_stats_on_wire,
    check_chaos_estimate,
    check_season_calendar,
    check_shipped_blocks,
    check_stats_history,
    check_capture_lag,
    check_capture_live_records,
    check_core_break,
    check_workshop_dispatch,
    check_capture_one_account,
    check_capture_region_routing,
    check_capture_rewards,
    check_capture_saves_once,
    check_capture_session_file,
    check_checklist_readings,
    check_checklist_limits,
    check_client_archive,
    check_client_fallbacks,
    check_client_overlay,
    check_client_sync,

    check_affinity,
    check_day_index,
    check_deck_catalogue,
    check_deck_rules,
    check_deck_turns,
    check_dot_types,
    check_event_names,
    check_event_shapes,
    check_excursions,
    check_expiry_captions,
    check_fringe_lightness,
    check_gacha_history,
    check_game_data,
    check_important_settings,
    check_instruction_files,
    check_faults_fit,
    check_lint,
    check_item_art,
    check_lazy_tabs,
    check_materials_targets,
    check_no_flash,
    check_optimizer_parity,
    check_optimizer_exact,
    check_qt_look,
    check_qt_spacing_audit,
    check_qt_shell,
    check_qt_capture_bridge,
    check_qt_optimizer,
    check_qt_checklist,
    check_qt_checklist_login,
    check_qt_combatants,
    check_qt_scoring,
    check_qt_fragments,
    check_qt_capture,
    check_qt_setup,
    check_qt_materials,
    check_qt_readjust,
    check_qt_disaster,
    check_qt_gacha,
    check_qt_epione,
    check_mitmproxy_probe,
    check_qt_tips,
    check_optimizer_starts_unselected,
    check_period_items,
    check_potential_nodes,
    check_presents,
    check_presettle,
    check_repo_root,
    check_runner_collects,
    check_runner_temp,
    check_runner_timers,
    check_settings_repair,
    check_settings_roundtrip,
    check_shared_facts,
    check_client_vs_server,
    check_shipped_defaults,
    check_sortie_progress,
    check_spacing_markers,
    check_spacing_registry,
    check_set_wordings,
    check_set_effects,
    check_story_chapters,
    check_disaster_challenges,
    check_fragment_costs,
    check_epione,
    check_readjust,
    check_style_once,
    check_tab_bars,
    check_tabs_build,
    check_type_ahead,
    check_ui_scales,
    check_unowned_combatants,
    check_upgrade_log_filters,
    check_upgraded_beats,
    check_update_notice,
    check_compare_defaults,
    check_doc_xrefs,
    check_preset_name_keys,
    check_potential_mean,
    check_potential_band,
    check_preset_weights,
    check_defaults_follow,
    check_settings_sync_rules,
    check_theme_scaling,
    check_window_render,
    check_dpi_hold,
    check_character_card_scales,
    check_scale_runs,
    check_wire_catalogue_reads,
    check_views_are_plain,
    check_qt_spacing_names,
)

# Cheapest and most locally-caused first, so a broken edit reports
# against the thing that broke it rather than after a minute of search.
CHECKS = [
    check_repo_root,
    check_instruction_files,
    check_faults_fit,
    check_lint,
    check_wire_catalogue_reads,
    check_views_are_plain,
    check_qt_spacing_names,
    check_sortie_progress,
    check_spacing_markers,
    check_spacing_registry,
    check_fringe_lightness,
    check_capital_band,
    check_addon_template,
    check_build_output,
    check_exe_contents,
    check_capture_batching,
    check_capture_coffee,
    check_capture_always_on,
    check_capture_ends_cleanly,
    check_hosts_file,
    check_login_hold,
    check_error_log,
    check_capture_event_state,
    check_capture_history,
    check_capture_chaos_runs,
    check_base_stats_on_wire,
    check_chaos_estimate,
    check_season_calendar,
    check_shipped_blocks,
    check_stats_history,
    check_capture_lag,
    check_capture_live_records,
    check_core_break,
    check_workshop_dispatch,
    check_capture_banners,
    check_certificate_removal,
    check_capture_one_account,
    check_capture_region_routing,
    check_capture_rewards,
    check_capture_saves_once,
    check_capture_session_file,
    check_gacha_history,
    check_adopt_exe_data,
    check_archive,
    check_client_archive,
    check_game_data,
    check_client_overlay,
    check_client_fallbacks,
    check_deck_catalogue,
    check_deck_rules,
    check_deck_turns,
    check_defaults_follow,
    check_settings_sync_rules,
    check_potential_nodes,
    check_item_art,
    check_materials_targets,
    check_excursions,
    check_presents,
    check_set_wordings,
    check_set_effects,
    check_dot_types,
    check_shipped_defaults,
    check_shared_facts,
    check_client_vs_server,
    check_settings_roundtrip,
    check_settings_repair,
    check_runner_collects,
    check_runner_temp,
    check_runner_timers,
    check_no_flash,
    check_bmp_glyphs,
    check_presettle,
    check_lazy_tabs,
    check_tab_bars,
    check_style_once,
    check_optimizer_starts_unselected,
    check_period_items,
    check_expiry_captions,
    check_day_index,
    check_checklist_readings,
    check_checklist_limits,
    check_client_sync,
    check_event_shapes,
    check_story_chapters,
    check_disaster_challenges,
    check_fragment_costs,
    check_epione,
    check_readjust,
    check_audit_states,
    check_window_render,
    check_dpi_hold,
    check_theme_scaling,
    check_tabs_build,
    check_event_names,
    check_type_ahead,
    check_scale_runs,
    check_ui_scales,
    check_character_card_scales,
    check_important_settings,
    check_upgrade_log_filters,
    check_upgraded_beats,
    check_update_notice,
    check_compare_defaults,
    check_doc_xrefs,
    check_preset_name_keys,
    check_potential_mean,
    check_potential_band,
    check_preset_weights,
    check_unowned_combatants,
    check_affinity,
    check_breakdown_reconciles,
    check_qt_look,
    check_qt_spacing_audit,
    check_qt_shell,
    check_qt_capture_bridge,
    check_qt_optimizer,
    check_qt_checklist,
    check_qt_checklist_login,
    check_qt_combatants,
    check_qt_scoring,
    check_qt_fragments,
    check_qt_capture,
    check_qt_setup,
    check_qt_materials,
    check_qt_readjust,
    check_qt_disaster,
    check_qt_gacha,
    check_qt_epione,
    check_mitmproxy_probe,
    check_qt_tips,
    check_optimizer_parity,
    check_optimizer_exact,
]

GREEN, RED, YELLOW, DIM, RESET = (
    "\033[32m", "\033[31m", "\033[33m", "\033[90m", "\033[0m")

# Every temporary folder a check makes lands in one folder per run,
# removed when the run ends. Most checks make theirs with `mkdtemp` and
# never remove it; left to them, every run adds dozens to %TEMP%. Pointing
# `tempfile` and the TEMP variables here covers them all at once, the
# processes they start included, without touching each check.
RUN_TEMP_PARENT = Path(tempfile.gettempdir()) / "vribbels-checks"
RUN_TEMP_ENV = "VRIBBELS_CHECKS_TEMP"
# A run killed before its cleanup leaves its folder; the next run takes
# any older than this. Longer than a `--full` run lasts.
STALE_RUN_S = 2 * 86400
CACHEDIR_TAG = ("Signature: 8a477f597d28d172789f06886806bc55\n"
                "# Temporary folders of checks/run_all.py; each run "
                "removes its own.\n")


def _remove_tree(folder):
    """rmtree that also takes read-only files -- git writes its objects
    read-only, and a plain rmtree stops at the first one on Windows."""
    def writable(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    shutil.rmtree(folder, onexc=writable)


def _run_temp():
    """A fresh folder for this run's temporary files, made the default."""
    RUN_TEMP_PARENT.mkdir(exist_ok=True)
    tag = RUN_TEMP_PARENT / "CACHEDIR.TAG"
    if not tag.exists():
        tag.write_text(CACHEDIR_TAG, encoding="ascii")
    for old in RUN_TEMP_PARENT.glob("run-*"):
        try:
            if time.time() - old.stat().st_mtime > STALE_RUN_S:
                _remove_tree(old)
        except OSError:
            pass
    here = Path(tempfile.mkdtemp(prefix="run-", dir=RUN_TEMP_PARENT))
    tempfile.tempdir = str(here)
    os.environ["TEMP"] = os.environ["TMP"] = str(here)
    return here


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--full", action="store_true",
                    help="optimizer parity on the newest snapshot, "
                         "unbounded")
    ap.add_argument("--list", action="store_true", help="list checks only")
    ap.add_argument("names", nargs="*", metavar="check",
                    help="run only these, by module name")
    args = ap.parse_args(argv)

    if args.list:
        for mod in CHECKS:
            print(f"  {_module(mod):<36} {mod.NAME}")
        return 0
    if args.names:
        wanted = {n if n.startswith("check_") else f"check_{n}"
                  for n in args.names}
        unknown = sorted(wanted - {_module(mod) for mod in CHECKS})
        if unknown:
            print(f"{RED}no such check{RESET}: {', '.join(unknown)} "
                  f"(--list names them)")
            return 2
        args.suite = [mod for mod in CHECKS if _module(mod) in wanted]
    else:
        args.suite = CHECKS

    # A run inside a run -- a check exercising this runner -- keeps the
    # outer run's folder: removing its own would pull the folder out from
    # under the outer run, every later check's temp files with it.
    if os.environ.get(RUN_TEMP_ENV):
        return _run(args)
    saved = (tempfile.tempdir, os.environ.get("TEMP"), os.environ.get("TMP"))
    run_temp = _run_temp()
    os.environ[RUN_TEMP_ENV] = str(run_temp)
    try:
        return _run(args)
    finally:
        del os.environ[RUN_TEMP_ENV]
        tempfile.tempdir = saved[0]
        for name, value in (("TEMP", saved[1]), ("TMP", saved[2])):
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        try:
            _remove_tree(run_temp)
        except OSError as e:
            print(f"{YELLOW}note{RESET} {DIM}could not remove {run_temp}: "
                  f"{e}{RESET}")


def _module(mod):
    """A check's module name, as the command line names it."""
    return getattr(mod, "__name__", "").rsplit(".", 1)[-1]


def _record_tk_roots():
    """Record every Tk root made from here on, until `undo()`.

    Returns (the list they land in, undo). Chains to whatever
    `Tk.__init__` was, so a run inside a run records into both."""
    try:
        import tkinter
    except ImportError:
        return [], lambda: None
    made = []
    before = tkinter.Tk.__init__

    def recording(self, *args, **kwargs):
        before(self, *args, **kwargs)
        made.append(self)

    def undo():
        tkinter.Tk.__init__ = before

    tkinter.Tk.__init__ = recording
    return made, undo


def _leftover_timers(made):
    """Cancel every `after()` the roots in `made` still hold, and name
    each by its callback (the script less tkinter's numeric prefix)."""
    left = []
    for root in made:
        try:
            pending = pending_timers(root)
        except Exception:                   # the interpreter is gone
            continue
        for aid, script in pending:
            root.tk.call("after", "cancel", aid)
            left.append(script.lstrip("0123456789") or script)
    return left


def _run(args):
    failed = skipped = 0
    started = time.time()
    for mod in args.suite:
        t = time.time()
        take_notes()               # anything left by a check that raised
        made, stop_recording = _record_tk_roots()
        try:
            kwargs = {"full": args.full} if mod is check_optimizer_parity else {}
            problems = mod.run(**kwargs)
        except Skip as why:
            print(f"{YELLOW}SKIP{RESET} {mod.NAME} {DIM}({why}){RESET}")
            skipped += 1
            continue
        except Exception as e:                     # a check itself broke
            print(f"{RED}ERROR{RESET} {mod.NAME}: "
                  f"{type(e).__name__}: {e}")
            failed += 1
            continue
        finally:
            # A timer outlives its root's destroy(), and the next check
            # to run Tk's event loop fires it into nothing: `invalid
            # command name "...check_queue"` under a check that had
            # nothing to do with it. Cancelled here so it cannot, and
            # the check that left it fails below. Pinned by
            # check_runner_timers.
            stop_recording()
            left = _leftover_timers(made)
            made.clear()
            # NOT redundant. A built tab is a reference cycle, so its Tk
            # Variables outlive the check as garbage, and the cyclic
            # collector runs on whichever thread next allocates enough.
            # On a later check's worker thread, each Variable.__del__
            # calls Tcl off the thread that made it and prints
            # "Exception ignored ... main thread is not in main loop"
            # under a check that had nothing to do with it. Collected
            # here, they go on the main thread. Pinned by
            # check_runner_collects.
            gc.collect()
            # NOT redundant either. What the server has said about the
            # game's tables is process-wide (`game_data.learned`), and
            # a check that loads data through the app installs it; left
            # in place, every later check comparing the tables with the
            # server would read the server back as the tables and pass.
            # Pinned by check_base_stats_on_wire.
            learned = sys.modules.get("game_data.learned")
            if learned is not None:
                learned.clear()
        if left:
            problems = list(problems) + [
                f"left {len(left)} Tk timer(s) pending on a root it "
                f"made: {', '.join(sorted(set(left)))}. destroy() deletes "
                f"a timer's command but not the timer, so the next check "
                f"that runs Tk's event loop fires each one into nothing "
                f"and prints 'invalid command name' under its own name. "
                f"Destroy the root with checks._harness.destroy_root."
            ]
        elapsed = f"{time.time() - t:.1f}s"
        if problems:
            print(f"{RED}FAIL{RESET} {mod.NAME} {DIM}{elapsed}{RESET}")
            for p in problems:
                print(f"       {p}")
            failed += 1
        else:
            print(f"{GREEN}ok{RESET}   {mod.NAME} {DIM}{elapsed}{RESET}")
        # A pass with part of its ground unchecked says so, rather than
        # reading the same as a pass that checked everything.
        for said in take_notes():
            print(f"       {YELLOW}note{RESET} {DIM}{said}{RESET}")

    total = len(args.suite)
    print(f"\n{total - failed - skipped}/{total} passed, {failed} failed, "
          f"{skipped} skipped in {time.time() - started:.1f}s")
    if not args.full and check_optimizer_parity in args.suite:
        print(f"{DIM}parity ran on the synthetic inventory; --full runs "
              f"the newest snapshot{RESET}")
    return 1 if failed else 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
