"""What the Setup & Settings tab shows, without a toolkit: its words,
what Setup Status reports, what the archive and the worker count read
as, and what Restore Defaults offers and says.
"""

import ctypes
import json
import subprocess
import sys
from pathlib import Path

from capture import (MITMDUMP_VERSION_TIMEOUT_S, MITMPROXY_BROKEN,
                     MITMPROXY_OK, MITMPROXY_SLOW, check_mitmproxy)
from defaults_sync import effective_presets


# The maintainer's Ko-fi page, which the Links panel's badge opens.
KOFI_URL = "https://ko-fi.com/eepycoding"
# And the maintainer's GitHub Sponsors page, which the button beside it opens.
SPONSORS_URL = "https://github.com/sponsors/Ikkoru"

RENAME_PLACEHOLDER = "Rename current preset to..."

# The switch under Window Size, and what it says when hovered.
FOLLOW_TEXT = "Update unchanged settings\nto new defaults automatically"
FOLLOW_TIP = (
    "Unchanged (default) settings will be automatically updated if changed "
    "in a new version.\n"
    "Settings affected: Gear Score presets, assigned presets, Combatant "
    "settings and the settings file. Settings you changed are always kept.\n"
    "Old settings are backed up.")
SHARE_NOTE = (
    "Saves game facts you have that the program does not. Please share "
    "them with me so the next release passes them on to everyone: the "
    "game doesn't store them forever, so players who start later lack them.\n"
    "Instructions: Press Export Facts and save the file. A popup will "
    "lead you to GitHub. Attach the file to the new issue. Write something "
    "cute in the title! Press Create. Nothing about your account is shared.")
CLIENT_BUTTON = "Browse..."
CLIENT_NOT_FOUND = "Not found"

# The certificate's removal: its button, its warning and the note
# beside it.
CERT_DANGER = "DANGER:"
CERT_DELETE = "Delete Certificate"
CERT_NOTE = ("If the certificate's key is obtained by a foe, they may be able "
             "to use it against you.\nOnce you no longer need this program, "
             "consider deleting the certificate and its key.")
# What `DANGER:` says when hovered.
CERT_DANGER_TIP = (
    "Anyone who gets a copy of %USERPROFILE%\\.mitmproxy, and can get "
    "between you and the internet, could read and alter your secure "
    "connections.\nOnce you no longer need this program, consider "
    "deleting the certificate.")

# The Compression dropdown's words, against what the setting stores.
# `Off` is a state of the same control rather than a separate switch:
# it is the same question, answered with "not at all".
ARCHIVE_WORDS = {
    "off": "Off",
    "balanced": "Balanced",
    "strongest": "Strongest",
}
ARCHIVE_NOTE = "Archives old captures. Applies on the next launch."


def megabytes(count: int) -> str:
    """A byte count as the reader would say it, never as `0.0 MB`."""
    if count >= 1e9:
        return "%.1f GB" % (count / 1e9)
    if count >= 1e6:
        return "%.1f MB" % (count / 1e6)
    if count:
        return "%.0f KB" % max(1, count / 1e3)
    return "none"

# What the scale dropdown is worth, and what a change to it needs.
SCALE_NOTE = "Applies on the next launch."

# The instructions, as a module constant: the LEFT COLUMN's width is
# computed from their widest line before any widget exists, so they
# cannot be built inside the function that lays them out.
INSTRUCTIONS = """STEP 1: Install Certificate
  - Click "Generate & Install Cert". When the certificate menu opens:
    1. Click "Install Certificate"
    2. Select "Local Machine"!
    3. Click Next. Click Yes in the UAC popup
    4. Select "Place all certificates in the following store"!
    5. Click Browse -> Select "Trusted Root Certification Authorities"!
    6. Click OK, Next, then Finish

STEP 2: Verify setup
  - Click "Check Status" to verify all components are ready
  - All items should show green checkmarks [OK]"""

# The optimizer's worker count. `Auto` is 0 in settings and `Off` is 1
# -- the optimizer takes the sequential path at one worker -- so the
# dropdown's words are mapped rather than parsed.
WORKERS_AUTO = "Auto"
WORKERS_OFF = "Off"
WORKERS_WARNING = (
    "Leave this on Auto unless you know what you are doing.\n"
    "Turning it Off makes the Optimizer MUCH slower."
)


# -------- per-kind metadata for the generalized restore dialog --------

RESTORE_KINDS = {
    "presets": {
        "dialog_title": "Restore Default Presets",
        "filename": "presets.json",
        "show_rename": True,
        "missing_label": "Restores all checked Gear Score presets to user file.",
    },
    "character_preset": {
        "dialog_title": "Restore Default Combatant Presets",
        "filename": "character_preset.json",
        "show_rename": False,
        "missing_label": "Restores default per-combatant preset assignments.",
    },
    "optimizer_settings": {
        "dialog_title": "Restore Default Combatant Settings",
        "filename": "optimizer_settings.json",
        "show_rename": False,
        "missing_label": "Restores default Optimizer-tab settings per Combatant.",
    },
}


# ---------------------------------------------------------- Setup Status

# What each line of Setup Status says while the worker probes, by key.
CHECKING = (
    ("python", "Checking Python..."),
    ("mitmproxy", "Checking mitmproxy..."),
    ("cert", "Checking certificate..."),
    ("admin", "Checking admin rights..."),
    ("client", "Checking game client..."),
)
# A line the probe found nothing for.
UNKNOWN = ("? Unknown", "yellow")


def run_version(cmd) -> str:
    """Run `cmd` and return its version output, or "" if it can't be
    established.

    Bounded and pipe-safe deliberately. On Windows a bare `python`
    usually resolves to the Microsoft Store's app-execution alias,
    which opens the Store instead of an interpreter and never closes
    the stdout pipe it inherited -- `communicate()` then waits on
    that pipe forever, with no timeout to stop it. So: stdin is
    closed so nothing can block waiting for input, a timeout caps
    the wait, and CREATE_NO_WINDOW keeps a console from flashing
    over the UI. The caller's worker thread is the real backstop,
    since a killed child's grandchildren can still hold the pipe open
    past the timeout.
    """
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=5,
            stdin=subprocess.DEVNULL, **kwargs,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    # Older Pythons report their version on stderr, not stdout.
    return ((result.stdout or "").strip()
            or (result.stderr or "").strip())


def mitmproxy_status(found):
    """Setup Status' mitmproxy line, (text, colour name), for a
    `capture.MitmproxyCheck`. A mitmdump too slow to answer is not
    called broken: the machine is busy, and Check Status asks again."""
    if found.state == MITMPROXY_OK:
        return ((f"[OK] mitmproxy {found.version}", "green") if found.version
                else ("[OK] mitmproxy installed", "green"))
    if found.state == MITMPROXY_SLOW:
        return (f"[?] mitmproxy did not answer in "
                f"{MITMDUMP_VERSION_TIMEOUT_S} s", "yellow")
    if found.state == MITMPROXY_BROKEN:
        return ("[X] mitmproxy not working", "red")
    return ("[X] mitmproxy not found", "red")


def prerequisites(settings_manager):
    """What Setup Status says, by key: (text, colour name) for each of
    `CHECKING`'s keys, and `client_path`, the game client's folder or
    None. Shells out and blocks, so it runs on a worker thread."""
    status = {}

    version = run_version(["python", "--version"])
    status["python"] = ((f"[OK] {version}", "green") if version
                        else ("[X] Python not found", "red"))
    status["mitmproxy"] = mitmproxy_status(check_mitmproxy())

    cert_path = Path.home() / ".mitmproxy" / "mitmproxy-ca-cert.cer"
    status["cert"] = (("[OK] Certificate exists", "green")
                      if cert_path.exists()
                      else ("[X] Certificate not generated", "red"))

    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            status["admin"] = ("[OK] Running as Administrator", "green")
        else:
            status["admin"] = ("[!] Not running as Administrator", "yellow")
    except Exception:
        status["admin"] = ("? Could not check admin status", "yellow")

    import game_client
    try:
        install = game_client.find_install(
            settings_manager.get("game_client_dir", "") or None)
    except Exception:
        install = None
    status["client"] = (("[OK] Client found", "green") if install
                        else ("[!] Client not found", "yellow"))
    status["client_path"] = str(install) if install else None
    return status


def wrap_path(path, measure, width):
    """`path`'s lines at `width` pixels, each broken after a `/`. A
    part with no `/` in reach is broken where the width runs out
    rather than left to stick past it. `measure(text)` is the text's
    width in the face the path is shown in."""
    parts = path.replace("\\", "/").split("/")
    pieces = [part + "/" for part in parts[:-1]] + [parts[-1]]
    lines, line = [], ""
    for piece in pieces:
        if line and measure(line + piece) > width:
            lines.append(line)
            line = ""
        while measure(piece) > width and len(piece) > 1:
            cut = len(piece)
            while cut > 1 and measure(piece[:cut]) > width:
                cut -= 1
            lines.append(piece[:cut])
            piece = piece[cut:]
        line += piece
    if line:
        lines.append(line)
    return "\n".join(lines)


def removal_report(done):
    """(what the certificate's removal says, whether anything failed)
    for a `capture.setup.CertificateRemoval`."""
    lines = []
    if done.stores:
        lines.append("Removed from the trusted certificates of: "
                     + ", ".join(done.stores) + ".")
    if done.files:
        lines.append("Deleted from %USERPROFILE%\\.mitmproxy: "
                     + ", ".join(done.files) + ".")
    if done.failures:
        lines.append("Not done:\n" + "\n".join(
            "%s: %s" % failure for failure in done.failures))
        return "\n\n".join(lines), True
    return "\n\n".join(lines or ["No mitmproxy certificate was found."]), \
        False


# ------------------------------------------------------- Share Game Data

def share_status(count):
    """(what the panel says, colour name) for `count` facts to share."""
    if count:
        return ("Not in the program yet: %d fact%s"
                % (count, "" if count == 1 else "s"), "yellow")
    return ("Nothing new: the program already has every fact your "
            "captures hold.", "green")


def share_unreadable(exc):
    """What the panel says when the captures could not be read."""
    return "Could not read your captures: %s" % exc, "red"


# ---------------------------------------------------------- the Settings

def archive_word(value):
    """The Compression dropdown's word for a stored setting."""
    return ARCHIVE_WORDS.get(str(value).lower(), ARCHIVE_WORDS["balanced"])


def archive_setting(word):
    """The stored setting a Compression word means, or None."""
    for key, shown in ARCHIVE_WORDS.items():
        if shown == word:
            return key
    return None


def archive_sizes(packed, loose):
    """The two size readings: the archive's, and the loose captures'
    beside it, which EXCLUDES the archive so the two add up."""
    return "Archive: %s" % megabytes(packed), "Loose: %s" % megabytes(loose)


def archive_tip(current, counted, error, held):
    """What the archive holds, as far as it has been counted: `current`
    the archive file's key or None, `counted` the key the count `held`
    (count, bytes inside) or `error` belongs to."""
    if current is None:
        return "Nothing archived yet."
    if counted != current:
        return "Counting the archived captures..."
    if error is not None:
        return "The archive could not be read: %s" % error
    count, inside = held
    if not count:
        return "Nothing archived yet."
    return ("%d archived capture%s, %s of captures inside."
            % (count, "" if count == 1 else "s", megabytes(inside)))


def delete_archive_prompt(count, inside, on_disk):
    """What Delete Archive asks before it deletes."""
    return ("Delete %d archived capture%s (%s of history, %s on disk)?\n\n"
            "This cannot be undone from inside the program."
            % (count, "" if count == 1 else "s", megabytes(inside),
               megabytes(on_disk)))


def workers_choices(cores):
    """`Auto`, `Off`, then every core count worth picking.

    **`1` is not offered**: the optimizer takes its sequential path at
    one worker, which is what `Off` already says, and two words for one
    behaviour is a question a user should not have to answer.
    """
    return [WORKERS_AUTO, WORKERS_OFF] + [str(n)
                                          for n in range(2, (cores or 1) + 1)]


def workers_word(stored):
    """The dropdown word for a stored `optimizer_workers` value."""
    try:
        value = int(stored)
    except (TypeError, ValueError):
        return WORKERS_AUTO
    if value <= 0:
        return WORKERS_AUTO
    if value == 1:
        return WORKERS_OFF
    return str(value)


def workers_setting(word):
    """The `optimizer_workers` value a dropdown word means, or None."""
    if word == WORKERS_AUTO:
        return 0
    if word == WORKERS_OFF:
        return 1
    try:
        return int(word)
    except ValueError:
        return None


# ------------------------------------------------------ Restore Defaults

def diffs(kind, mgr, defaults_path):
    """(missing, changed) for the given kind: lists of (key, display
    name), sorted by display name."""
    if kind == "presets":
        return diff_presets(mgr, defaults_path)
    if kind == "character_preset":
        return diff_character_preset(mgr, defaults_path)
    if kind == "optimizer_settings":
        return diff_optimizer_settings(mgr, defaults_path)
    return [], []


def diff_presets(preset_mgr, defaults_path):
    """presets.json diff: by NAME. Missing = in defaults, not in user.
    Changed = in both, weights differ.
    Tombstoned defaults ARE included in missing -- this dialog is the
    intended way to bring them back, overriding the tombstone."""
    from preset_manager import weights_equal
    try:
        with open(defaults_path, encoding="utf-8") as f:
            default_data = json.load(f)
    except Exception:
        return [], []
    default_presets = default_data.get("presets", {})
    if not isinstance(default_presets, dict):
        return [], []
    # The shipped presets as this launch has them: re-worked where
    # the game client's max rolls moved them (`presets_follow`).
    default_presets = effective_presets(default_presets)

    user_presets = preset_mgr.presets
    missing, changed = [], []
    for name, default_weights in default_presets.items():
        if not isinstance(default_weights, dict):
            continue
        if name not in user_presets:
            missing.append((name, name))
            continue
        # Missing keys on either side count as 1.0, the manager's pad.
        if not weights_equal(default_weights, user_presets[name]):
            changed.append((name, name))
    missing.sort(key=lambda x: x[1].lower())
    changed.sort(key=lambda x: x[1].lower())
    return missing, changed


def diff_character_preset(char_preset_mgr, defaults_path):
    """character_preset.json diff: by RES_ID (v2 schema).

    `None` (no preset assigned, i.e. the "Default Preset" UI state)
    is treated as a non-opinion on BOTH sides. Bucket rules:
      - defaults' value is None   -> skip (nothing to offer)
      - user's value is None/missing, defaults' non-null -> Missing
      - both non-null and differ  -> Changed
      - both non-null and match   -> skip

    Do NOT flag user=None vs default=non-null as "Changed": a user
    who resets an assignment to Default Preset would then see that
    character pop up in Replace Changed, which reads as noise.

    Both files are normalized to v2 first so mixed-version files
    compare correctly.
    """
    try:
        with open(defaults_path, encoding="utf-8") as f:
            default_raw = json.load(f)
    except Exception:
        return [], []

    try:
        from character_preset_manager import normalize_to_v2
    except ImportError:
        return [], []
    default_v2 = normalize_to_v2(default_raw)
    default_assignments = default_v2.get("assignments", {})
    default_name_hints = default_v2.get("name_hints", {})

    user_assignments = char_preset_mgr.assignments_by_id
    user_name_hints = char_preset_mgr.name_hints

    missing, changed = [], []
    for rid, default_preset in default_assignments.items():
        # Defaults have nothing meaningful to offer -> never flag.
        if default_preset is None:
            continue
        display = (
            default_name_hints.get(rid)
            or user_name_hints.get(rid)
            or rid
        )
        # .get returns None for absent keys -- the two paths
        # ("key missing" and "key present with None value") collapse
        # into the same Missing bucket below, which matches the user's
        # mental model that "Default Preset assigned" == "no opinion".
        user_preset = user_assignments.get(rid)
        if user_preset is None:
            missing.append((rid, display))
            continue
        if user_preset != default_preset:
            changed.append((rid, display))
    missing.sort(key=lambda x: x[1].lower())
    changed.sort(key=lambda x: x[1].lower())
    return missing, changed


def diff_optimizer_settings(opt_settings_mgr, defaults_path):
    """optimizer_settings.json diff: by RES_ID.
    Missing = in defaults, not in user. Changed = in both, the
    per-char settings dict differs (name_hint excluded from the
    comparison since it's cosmetic).
    """
    try:
        with open(defaults_path, encoding="utf-8") as f:
            default_raw = json.load(f)
    except Exception:
        return [], []
    default_chars = default_raw.get("characters", {})
    if not isinstance(default_chars, dict):
        return [], []

    user_chars = opt_settings_mgr.data.get("characters", {})
    if not isinstance(user_chars, dict):
        user_chars = {}

    missing, changed = [], []
    for rid, default_entry in default_chars.items():
        if not isinstance(default_entry, dict):
            continue
        display = default_entry.get("name_hint") or rid
        user_entry = user_chars.get(rid)
        if user_entry is None:
            missing.append((rid, display))
            continue
        if not dict_equal_excluding_keys(
            default_entry, user_entry, ("name_hint",),
        ):
            changed.append((rid, display))
    missing.sort(key=lambda x: x[1].lower())
    changed.sort(key=lambda x: x[1].lower())
    return missing, changed


def dict_equal_excluding_keys(a: dict, b: dict, exclude_keys) -> bool:
    """Deep-equality test excluding given top-level keys (e.g.
    "name_hint" for the optimizer_settings per-char dicts).
    Recurses into nested dicts via Python's `==`."""
    exclude_set = set(exclude_keys)
    a_clean = {k: v for k, v in a.items() if k not in exclude_set}
    b_clean = {k: v for k, v in b.items() if k not in exclude_set}
    return a_clean == b_clean


def rename_target(text):
    """The name a Rename field asks for: its text, stripped, or "" where
    it still holds the placeholder."""
    new_name = text.strip()
    return "" if new_name == RENAME_PLACEHOLDER else new_name


def rename_error(restoring, renames, existing):
    """What is wrong with the presets' renames, or None.

    `restoring` the missing presets ticked to restore; `renames` each
    ticked replacement whose Rename is ticked, to its field's text, in
    the dialog's order; `existing` the user's preset names.
    """
    rename_targets = {}
    for name, text in renames.items():
        new_name = rename_target(text)
        if not new_name:
            return (
                f"Preset '{name}': Rename is checked but the new name "
                f"is empty. Either fill in a new name or uncheck "
                f"'Also Rename and Keep Current'."
            )
        rename_targets[name] = new_name

    seen_new = set()
    for orig, new_name in rename_targets.items():
        if new_name in existing and new_name != orig:
            return (
                f"Preset '{orig}': new name '{new_name}' already "
                f"exists. Pick a different name."
            )
        if new_name in seen_new:
            return (
                f"Preset '{orig}': new name '{new_name}' is also "
                f"used by another rename. Names must be unique."
            )
        seen_new.add(new_name)

    for name in restoring:
        if name in seen_new:
            return (
                f"Preset '{name}' is being restored AND used as a "
                f"rename target. Pick a different rename name."
            )
    return None


def restore_summary(counts, refreshed):
    """What a finished restore says: `counts` [(n, what was done)], the
    zero ones left out, and the tab it refreshed."""
    parts = [f"{n} {what}" for n, what in counts if n]
    return ("Done: " + ", ".join(parts) + ".\n\n"
            f"The {refreshed} tab has been refreshed.")


# The tab a restore of each kind refreshes, by the name the summary
# gives it.
RESTORE_REFRESHES = {"presets": "Gear Score", "character_preset": "Combatants",
                     "optimizer_settings": "Optimizer"}


def apply_restore(kind, mgr, default_raw, restore, replace, renames=None):
    """Write a restore: the keys in `restore` (missing ones) and
    `replace` (changed ones) taken from the bundled defaults
    `default_raw`. For presets, `renames` {name: new name} keeps the
    user's preset under its new name before the default replaces it.
    Returns what the finished restore says."""
    if kind == "presets":
        return _apply_presets(mgr, default_raw, restore, replace,
                              renames or {})
    if kind == "character_preset":
        return _apply_character_preset(mgr, default_raw, restore, replace)
    if kind == "optimizer_settings":
        return _apply_optimizer_settings(mgr, default_raw, restore, replace)
    return "Done."


def _apply_presets(preset_mgr, default_raw, restore, replace, renames):
    default_presets = default_raw.get("presets", {})
    if not isinstance(default_presets, dict):
        raise ValueError("Bundled defaults file is structurally invalid.")
    # As the dialog offered them: re-worked where the client's rolls
    # moved them.
    default_presets = effective_presets(default_presets)
    targets = {name: rename_target(text) for name, text in renames.items()}
    targets = {name: new for name, new in targets.items() if new}
    replace_only = [name for name in replace if name not in targets]
    for orig, new_name in targets.items():
        user_weights = preset_mgr.presets.get(orig, {})
        preset_mgr.save_preset(new_name, dict(user_weights),
                               set_selected=False)
    for name in [*targets, *replace_only, *restore]:
        weights = default_presets.get(name)
        if isinstance(weights, dict):
            preset_mgr.save_preset(name, dict(weights), set_selected=False)
    return restore_summary(
        [(len(restore), "restored"), (len(targets), "renamed + replaced"),
         (len(replace_only), "replaced")], RESTORE_REFRESHES["presets"])


def _apply_character_preset(char_preset_mgr, default_raw, restore, replace):
    from character_preset_manager import normalize_to_v2
    default_v2 = normalize_to_v2(default_raw)
    assignments = default_v2.get("assignments", {})
    hints = default_v2.get("name_hints", {})
    for rid in [*restore, *replace]:
        char_preset_mgr.set_preset_by_id(rid, assignments.get(rid),
                                         name_hint=hints.get(rid, ""))
    return restore_summary(
        [(len(restore), "restored"), (len(replace), "replaced")],
        RESTORE_REFRESHES["character_preset"])


def _apply_optimizer_settings(opt_settings_mgr, default_raw, restore,
                              replace):
    import copy
    default_chars = default_raw.get("characters", {})
    if not isinstance(default_chars, dict):
        raise ValueError("Bundled defaults file is structurally invalid.")
    user_chars = opt_settings_mgr.data.setdefault("characters", {})
    counts = []
    for keys in (restore, replace):
        done = 0
        for rid in keys:
            entry = default_chars.get(rid)
            if isinstance(entry, dict):
                user_chars[rid] = copy.deepcopy(entry)
                done += 1
        counts.append(done)
    # The manager's own write: the whole file, atomically.
    opt_settings_mgr._write()
    return restore_summary(
        [(counts[0], "restored"), (counts[1], "replaced")],
        RESTORE_REFRESHES["optimizer_settings"])
