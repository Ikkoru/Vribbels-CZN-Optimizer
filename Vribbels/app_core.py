"""What the Qt main window holds that is not a widget: the settings
folder made readable, the managers, the optimizer, the game client's
facts, and a load of a snapshot.

No toolkit. The window owns one `AppCore`, builds its tabs over it, and
says on screen what it reports: the settings repaired, the defaults
that would not install, what the startup sync changed. A check can make
one over a scratch data folder and drive it with no window at all.

The Tk shell does the same in `czn_optimizer_gui.OptimizerGUI`, in its
own words; it is frozen to bug fixes and goes when the port ships
(`plan_qt_port.md`, phase 7). A fix to startup made there belongs here
too.

Order matters, and is the Tk shell's: the settings folder is mended
before anything reads it, the bundled defaults are synced before any
manager loads, and `SettingsManager` comes first, since
`PresetManager` stores its selection through it.
"""

import os
import threading
import time
from pathlib import Path

import defaults_sync
import error_log
import game_client
import perf_log
import settings_repair
import shared_facts
from defaults_sync import sync_defaults


def settings_repairs_notice(repairs):
    """(title, text) telling the user which settings files did not
    read, and what was done with each (`settings_repair`); None where
    every file read."""
    if not repairs:
        return None
    try:
        lines = "\n\n".join(repair.describe() for repair in repairs)
    except Exception:                                    # noqa: BLE001
        # A paragraph that will not build must cost neither the launch
        # nor the notice: the files were moved all the same.
        lines = ("Each one's original is kept beside it, as "
                 "<name>_corrupted.json, in the settings folder.")
    tail = ""
    if any(r.shipped and r.outcome == settings_repair.REPAIRED
           and r.cost_something for r in repairs):
        tail = ("\n\nRestore Defaults, on the Setup & Settings tab, "
                "brings back shipped presets and combatant settings "
                "that were lost.")
    title = ("Settings files repaired" if len(repairs) > 1
             else "Settings file repaired")
    return title, ("Some settings could not be read as they were saved:"
                   f"\n\n{lines}{tail}")


def sync_failures_notice(failures):
    """(title, text) when the bundled defaults could not be installed;
    None otherwise. Only the stages whose failure the USER feels: the
    maintainer bootstrap writes INTO `default_settings/` and only ever
    fires on the maintainer's own machine, so its failure is logged and
    nothing more."""
    shown = [f for f in failures if f[0] != "maintainer bootstrap"]
    if not shown:
        return None
    lines = "\n".join(f"  {fname}: {msg}" for _stage, fname, msg in shown)
    return ("Default settings could not be installed",
            "The bundled defaults could not be copied into your settings "
            f"folder:\n\n{lines}\n\nThe program will run, but scoring "
            "presets and per-combatant settings may be missing or "
            "incomplete. The usual cause is a permissions problem on the "
            "settings folder.")


class AppCore:
    """The data a window shows, made ready in the order startup needs.

    `data_dir` holds `settings/` and `snapshots/`; `defaults_dir` the
    bundled defaults.
    """

    def __init__(self, data_dir, defaults_dir):
        from optimizer import GearOptimizer
        self.data_dir = Path(data_dir)
        self.defaults_dir = Path(defaults_dir)
        self.settings_dir = self.data_dir / "settings"
        self.optimizer = GearOptimizer()
        self.started_at = time.perf_counter()
        # A settings file that will not read is mended, or set aside for
        # the sync to replace, BEFORE anything reads the folder: the sync
        # and every manager would read it as empty and save that over it.
        self.settings_repairs = settings_repair.repair_folder(
            self.settings_dir)
        # Never silently. A sync that fails leaves a new user with no
        # presets in a program that looks healthy.
        try:
            self.sync_failures = sync_defaults(
                self.settings_dir, self.defaults_dir) or []
        except Exception as exc:                         # noqa: BLE001
            self.sync_failures = [("sync", "default_settings", str(exc))]
        for stage, fname, msg in self.sync_failures:
            perf_log.log("defaults_sync:FAILED", stage=stage, file=fname,
                         error=msg)
        settings_repair.note_defaults(self.settings_repairs,
                                      self.settings_dir)
        self._make_managers()
        self.shared_facts = shared_facts.load(
            shared_facts.shipped_path(self.defaults_dir))
        # What a client read on a worker hands over; see `client_read`.
        self.client_facts = None
        self.client_reading = False
        self.presets_followed = False

    def _make_managers(self):
        from character_preset_manager import CharacterPresetManager
        from checklist_manager import ChecklistManager
        from config import AppConfig
        from game_data import CHARACTERS
        from log_presets_manager import LogPresetsManager
        from optimizer_settings_manager import OptimizerSettingsManager
        from preset_manager import PresetManager
        from settings_manager import SettingsManager
        base = self.data_dir
        # FIRST: PresetManager keeps the selected preset through it.
        self.settings_manager = SettingsManager(base)
        self.settings_manager.load()
        self.preset_manager = PresetManager(
            base, settings_manager=self.settings_manager)
        self.preset_manager.load()
        self.character_preset_manager = CharacterPresetManager(base)
        self.character_preset_manager.load()
        # New combatants in characters.py get an entry on the next start.
        self.optimizer_settings_manager = OptimizerSettingsManager(base)
        self.optimizer_settings_manager.load()
        self.optimizer_settings_manager.bootstrap_known_characters(
            CHARACTERS)
        self.log_presets_manager = LogPresetsManager(base)
        self.log_presets_manager.load()
        self.checklist_manager = ChecklistManager(base)
        self.checklist_manager.load()
        self.log_presets_manager.ensure_ids(str(rid) for rid in CHARACTERS)
        # A legacy config.json folded in, and the key order materialised.
        try:
            self.settings_manager.apply_layout((
                base / "settings" / "config.json", base / "config.json"))
        except Exception:                                # noqa: BLE001
            error_log.note("folding a legacy config.json")
        self.config = AppConfig(self.settings_manager)
        perf_log.configure(base, enabled=bool(
            self.settings_manager.get("debug_perf_log", False)))
        # The optimizer reads the per-combatant "Optimize at" level here.
        self.optimizer.settings_manager = self.settings_manager

    # ------------------------------------------------------------ notices

    def repairs_notice(self):
        return settings_repairs_notice(self.settings_repairs)

    def sync_notice(self):
        return sync_failures_notice(self.sync_failures)

    # ------------------------------------------------------------ the client

    def client_read(self):
        """Start reading what the game client says (`game_client`).
        The cache answers at once where it holds the client's current
        build; else a worker reads, and `client_facts` holds what it
        found once `client_reading` falls. Returns the worker, or None
        where there was nothing to wait for."""
        self.client_facts = None
        self.client_reading = False
        try:
            install = game_client.find_install(
                self.settings_manager.get("game_client_dir", "") or None)
            held = game_client.cached(self.settings_dir, install)
        except Exception as exc:                         # noqa: BLE001
            perf_log.log("game_client:FAILED", error=repr(exc))
            return None
        if install is not None:
            self._client_archive(install)
        if held is not None or install is None:
            # With no client to read, the last read of an earlier build
            # stands where it is newer than the shipped names.
            game_client.use(held if held is not None
                            else game_client.fallback(self.settings_dir))
            self.character_preset_manager.relink_names()
            return None

        def work():
            try:
                self.client_facts = game_client.refresh(self.settings_dir,
                                                        install)
            except Exception as exc:                     # noqa: BLE001
                perf_log.log("game_client:FAILED", error=repr(exc))
                self.client_facts = game_client.fallback(self.settings_dir)
            finally:
                self.client_reading = False

        self.client_reading = True
        thread = threading.Thread(target=work, daemon=True,
                                  name="client read")
        thread.start()
        return thread

    def _client_archive(self, install):
        """This build's whole client data kept (`client_archive`), on a
        worker, where the folder exists (the opt-in) and lacks it."""
        import client_archive
        folder = client_archive.folder_of(self.data_dir)
        try:
            if not client_archive.needs(folder,
                                        game_client.build_of(install)):
                return
        except Exception as exc:                         # noqa: BLE001
            perf_log.log("client_archive:FAILED", error=repr(exc))
            return

        def work():
            try:
                done = client_archive.archive(game_client.Client(install),
                                              folder)
                perf_log.log("client_archive", result=done)
            except Exception as exc:                     # noqa: BLE001
                perf_log.log("client_archive:FAILED", error=repr(exc))

        threading.Thread(target=work, daemon=True,
                         name="client archive").start()

    def apply_client_facts(self):
        """Lay a finished read's facts over the shipped ones. Returns
        whether there were any. On the window's thread, which then
        redraws what shows them."""
        facts, self.client_facts = self.client_facts, None
        if facts is None:
            return False
        game_client.use(facts)
        # NOT redundant with a load's fold: a combatant only the client
        # names was added by her name before this read, and the cached
        # lookups predate her.
        self.character_preset_manager.relink_names()
        return True

    def presets_follow_client(self):
        """Re-work the shipped presets for the client's max rolls and
        hand them to every preset the player never edited
        (`defaults_sync.presets_follow`). Returns (changed, rolls
        moved); a launch from source tells the maintainer where the
        rolls moved (`launch.ROLLS_MOVED`)."""
        import preset_derivation
        self.presets_followed = True
        try:
            changed = defaults_sync.presets_follow(
                self.settings_dir, self.defaults_dir, self.preset_manager)
            moved = preset_derivation.rolls_moved(
                preset_derivation.read_archetypes(self.defaults_dir))
        except Exception as exc:                         # noqa: BLE001
            perf_log.log("presets_follow:FAILED", error=repr(exc))
            return False, False
        return bool(changed), bool(moved)

    # ------------------------------------------------------------ defaults

    def undo_defaults_update(self):
        """Put back the settings files this launch changed, and reload
        the managers holding them (`defaults_sync.undo`). Returns the
        names put back."""
        from game_data import CHARACTERS
        restored = defaults_sync.undo(self.settings_dir)
        managers = {"presets.json": self.preset_manager,
                    "character_preset.json": self.character_preset_manager,
                    "optimizer_settings.json":
                        self.optimizer_settings_manager,
                    "settings.json": self.settings_manager}
        for name in restored:
            if name in managers:
                managers[name].load()
        if "optimizer_settings.json" in restored:
            # The backup predates this launch's own entries for new
            # combatants, which the bootstrap makes again.
            self.optimizer_settings_manager.bootstrap_known_characters(
                CHARACTERS)
        return restored

    def open_settings_backup(self):
        """This launch's settings backup, in Explorer."""
        folder = defaults_sync.report.backup
        if folder is not None:
            try:
                os.startfile(str(folder))
            except (OSError, AttributeError):
                pass

    # ------------------------------------------------------------ a load

    def learn_from_readings(self):
        """What the server has said about bases and partner flats -- the
        account's own battle readings and the shipped ones -- into
        `game_data.learned`, before a load computes a stat."""
        import base_stats_store
        from game_data import learned
        battles, _note = base_stats_store.read(self.data_dir / "snapshots")
        own = shared_facts.readings_of(battles)
        learned.install(
            shared_facts.levelled_with(own[shared_facts.BASES],
                                       self.shared_facts,
                                       shared_facts.BASES),
            shared_facts.levelled_with(own[shared_facts.PARTNER_FLATS],
                                       self.shared_facts,
                                       shared_facts.PARTNER_FLATS))

    def load(self, path):
        """Load the snapshot at `path` into the optimizer, and give every
        combatant in it an entry in the preset and Log Presets files.
        Raises what the load raises; the window says so."""
        self.learn_from_readings()
        self.optimizer.load_data(str(path))
        self.ensure_characters()

    def ensure_characters(self):
        """Every combatant loaded has a row in character_preset.json
        (no preset) and log_presets.json (selected). New ids only."""
        try:
            names = (set(self.optimizer.characters.keys())
                     | set(self.optimizer.character_info.keys()))
            self.character_preset_manager.ensure_characters(names)
        except Exception:                                # noqa: BLE001
            error_log.note("adding new combatants to character_preset.json")
        try:
            ids = [str(ci.res_id)
                   for ci in self.optimizer.character_info.values()
                   if getattr(ci, "res_id", 0)]
            self.log_presets_manager.ensure_ids(ids)
        except Exception:                                # noqa: BLE001
            error_log.note("adding new combatants to log_presets.json")
