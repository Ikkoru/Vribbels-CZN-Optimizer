"""What a launch does around its window, with no toolkit: where the
user's data lives, the UI scale it asked for, the single-instance lock,
the Administrator prompt and the relaunch it leads to, the offer to
restore a hosts file left half-written, and the notice a launch from
source raises where the game client and the program's tables part.

Both shells call these -- `czn_optimizer_gui.py` (Tk) and
`czn_optimizer_qt.py` -- so neither toolkit is imported here, and the
pre-window prompts are native Windows message boxes: a Tk root made and
destroyed before the real one leaves the process unable to pump events
for the root that follows (`win_message`).
"""

import ctypes
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

from capture import MAINTAINER_ENV
from capture.constants import BASE_DIR
from defaults_sync import resolve_defaults_dir
from scale_choices import DEFAULT_SCALE

# ------------------------------------------------------------ the data

def user_data_dir() -> Path:
    """Return the directory that holds user-modifiable state
    (settings/, snapshots/, etc.).

    Frozen build (PyInstaller):
        Next to the .exe (sys.executable.parent). Files written here
        persist across runs.

    Dev / source run:
        `Vribbels/` -- or the scratch copy a spacing audit of an empty
        state runs in (see `audit_states`).

    Why this matters: in a frozen build, `__file__` resolves to a path
    inside PyInstaller's `_MEIPASS` temp dir, which is wiped on exit.
    Using `__file__`-based paths for user data in a frozen build would
    silently lose every save the moment the program closes.

    **It is capture's BASE_DIR**, the folder snapshots/ hangs off, so
    the two can never point at different places.

    Bundled read-only defaults (`default_settings/`) are not user data
    and resolve from the program instead: see `defaults_dir`.
    """
    return BASE_DIR


def defaults_dir() -> Path:
    """The bundled defaults the startup sync installs from.

    From the PROGRAM, not from `user_data_dir()`: the two are one
    folder in a source run, except under an audit state, whose copy has
    no defaults of its own -- see `audit_states`. Taken from the data
    folder, a fresh state would install nothing.
    """
    return resolve_defaults_dir(Path(__file__).resolve().parent)


# ------------------------------------------------------------ the scale

def saved_ui_scale():
    """The UI scale from settings, without building a manager for it.

    A shell needs this before its first window and the app's own
    `SettingsManager` is created well after, so the file is read
    directly. A file that will not parse is read the way its repair
    will read it, later in the launch; anything still unreadable is the
    default -- a scale is not worth failing to start over.
    """
    import settings_repair
    path = user_data_dir() / "settings" / "settings.json"
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle).get("ui_scale", DEFAULT_SCALE)
    except Exception:                       # missing, unreadable, malformed
        salvaged = settings_repair.salvage(path)
        return (salvaged or {}).get("ui_scale", DEFAULT_SCALE)


# ------------------------------------------------------------ one copy

# Loopback port used as a process-wide single-instance lock. Picked from
# the IANA dynamic/private range (49152-65535) at a value with no known
# common-software collisions. The port is only bound for the lifetime of
# the process; the OS frees it on exit (clean or crash), so we don't need
# stale-lockfile cleanup the way a file-based scheme would. **Both
# shells take the same port**: the Tk and the Qt program read and write
# the same settings/ and snapshots/, so only one of them may run.
SINGLE_INSTANCE_PORT = 53117

ALREADY_RUNNING_TITLE = "Already Running"
ALREADY_RUNNING_TEXT = (
    "Another instance of Vribbels CZN Optimizer (Ikkoru) is already "
    "running.\n\nOnly one instance can run at a time.")


def acquire_single_instance_lock():
    """Try to bind a localhost socket as a single-instance lock.

    Returns the bound socket (which the caller must keep alive for the
    lifetime of the program -- letting it go out of scope releases the
    lock) on success, or None if another instance is already running.

    A note on cross-platform behavior: SO_REUSEADDR is intentionally NOT
    set, because we WANT the bind to fail when another instance holds
    the port. On Linux/macOS that's the default; on Windows it's also the
    default unless SO_REUSEADDR is explicitly set, so this works on all
    three.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
        s.listen(1)
        return s
    except OSError:
        s.close()
        return None


# ------------------------------------------------------------ elevation

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except (AttributeError, OSError):          # not Windows, or no shell32
        return False


MB_OK = 0x00000000
MB_YESNO = 0x00000004
MB_ICONQUESTION = 0x00000020
MB_ICONWARNING = 0x00000030
MB_SETFOREGROUND = 0x00010000
MB_TOPMOST = 0x00040000
IDYES = 6

# ShellExecuteW's result when the user dismissed the UAC prompt
# (SE_ERR_ACCESSDENIED), as opposed to elevation failing for a reason
# worth reporting.
SE_ERR_ACCESSDENIED = 5

ADMIN_TITLE = "Administrator Required"
ADMIN_TEXT = (
    "This application needs Administrator privileges for the capture "
    "feature.\n\nDo you want to restart with elevated permissions?\n\n"
    "(Click 'No' to continue without capture functionality)")


def win_message(title: str, text: str, flags: int) -> int:
    """Show an owner-less native Windows message box and return its ID*
    result (0 if the call itself fails). Always foreground + topmost:
    these prompts appear before the app has a window of its own, and
    launching from an Explorer window otherwise leaves them behind it.

    Native rather than a toolkit's: under Tk, a root created and
    destroyed before the real one leaves the real window frozen.
    """
    try:
        return ctypes.windll.user32.MessageBoxW(
            None, text, title, flags | MB_SETFOREGROUND | MB_TOPMOST
        )
    except Exception:
        return 0


# **What carries the working-copy marker across an elevation.** The
# `zRUN*.bat` launchers set `VRIBBELS_DEV`, and a UAC relaunch does not
# inherit it: `ShellExecuteW`'s "runas" starts the elevated copy with a
# fresh environment, so the process that actually captures never saw
# the variable. The flag is passed instead, and read back only where
# the program is running from source -- a frozen build ignores it, so
# the switch stays closed by construction rather than by trust.
DEV_FLAG = "--dev"


def adopt_dev_flag(argv):
    """Turn a relayed `--dev` back into the environment variable.

    Answers whether it was adopted, which is what the check reads.
    """
    if getattr(sys, "frozen", False) or DEV_FLAG not in argv:
        return False
    os.environ[MAINTAINER_ENV] = "1"
    return True


def run_as_admin() -> int:
    """Relaunch this program elevated.

    Returns the raw ShellExecuteW result: > 32 means the elevated copy
    started and this process should exit; SE_ERR_ACCESSDENIED means the
    user dismissed the UAC prompt; any other small value is a real
    failure. 0 if the call raised or the platform isn't Windows.

    **The working-copy marker rides along as `DEV_FLAG`**, because the
    environment does not survive the elevation.
    """
    if sys.platform != "win32":
        return 0

    try:
        extra = ([DEV_FLAG]
                 if os.environ.get(MAINTAINER_ENV)
                 and DEV_FLAG not in sys.argv else [])
        # Quoted the way the new process's C runtime splits them, so an
        # argument holding a space or a quote arrives as one.
        script = sys.executable
        if getattr(sys, 'frozen', False):
            params = subprocess.list2cmdline(sys.argv[1:] + extra)
        else:
            params = subprocess.list2cmdline(sys.argv + extra)

        return ctypes.windll.shell32.ShellExecuteW(
            None, "runas", script, params, None, 1
        )
    except Exception as e:
        print(f"Failed to elevate: {e}")
        return 0


def ask_to_elevate(say=win_message):
    """The Administrator prompt, and the relaunch on a Yes. Returns True
    where an elevated copy started and this process should exit.
    Dismissing the UAC prompt is a decision, not a failure; only an
    elevation that actually went wrong is reported."""
    if say(ADMIN_TITLE, ADMIN_TEXT, MB_YESNO | MB_ICONQUESTION) != IDYES:
        return False
    ret = run_as_admin()
    if ret > 32:
        return True
    if ret != SE_ERR_ACCESSDENIED:
        say("Elevation Failed", "Could not get administrator privileges.",
            MB_OK | MB_ICONWARNING)
    return False


# ------------------------------------------------------------ the hosts file

HOSTS_DAMAGED_TITLE = "Hosts File May Be Damaged"


def offer_hosts_restore(say, admin, backups=None):
    """Ask, before the window opens, about a hosts-file rewrite that never
    finished.

    The program rewrites the hosts file in place only where Windows
    refuses to swap a new one in whole, and marks that write while it
    runs (`capture/hosts.py`). A marker still there means the program
    stopped in the middle: the file may have lost lines, and a player
    who does not read hosts files would never know. So it is said
    loudly, with the copy taken just before, and put back on a Yes.

    `say(title, text, flags)` shows a native box and returns its button;
    `admin()` says whether the file can be written. Without Administrator
    rights the box says how to restore it and the marker stays, so the
    elevated launch asks again.
    """
    from capture import hosts as hosts_file
    from capture.constants import SERVERS
    from capture.manager import hosts_backups_dir

    backups = backups or hosts_backups_dir(user_data_dir())
    found = hosts_file.interrupted(backups)
    if found is None:
        return
    hosts_path, copy = found

    def lines(path):
        try:
            return len(hosts_file.read(path).splitlines())
        except OSError:
            return "?"

    told = (f"Vribbels CZN Optimizer was rewriting the Windows hosts file "
            f"when it last stopped, so the file may have lost lines.\n\n"
            f"The hosts file now holds {lines(hosts_path)} lines; the copy "
            f"taken just before holds {lines(copy)}.\n\n"
            f"Hosts file: {hosts_path}\nCopy: {copy}\n\n")
    if not admin():
        say(HOSTS_DAMAGED_TITLE,
            told + "Start the program as Administrator to be asked to put "
            "the copy back, or copy it over the hosts file yourself.",
            MB_OK | MB_ICONWARNING)
        return
    answer = say(HOSTS_DAMAGED_TITLE,
                 told + "Put the copy back now?\n\nYes: restore it.\nNo: "
                 "keep the file as it is. The copy stays where it is.",
                 MB_YESNO | MB_ICONWARNING)
    try:
        hosts_file.settle(backups, restore=(answer == IDYES))
        if answer == IDYES:
            # The copy may hold the redirect the rewrite was taking out.
            hosts_file.remove(
                hosts_path, [h for c in SERVERS.values() for h in c.hosts],
                backups, lambda line: None)
    except (OSError, hosts_file.HostsError) as e:
        say(HOSTS_DAMAGED_TITLE,
            f"The copy could not be put back ({e}). Copy {copy} over "
            f"{hosts_path} yourself, as Administrator.",
            MB_OK | MB_ICONWARNING)


# ------------------------------------------------------------ the client

# What a source run tells the maintainer when the game client's max
# substat rolls are not those the shipped presets were derived with.
ROLLS_MOVED = (
    "The game client's highest substat rolls are not the ones the shipped "
    "Gear Score presets were derived with (preset_archetypes.json). This "
    "launch scores by the client's, and re-worked every preset you never "
    "edited.\n\nTo ship them: update the rolls in game_data/constants.py "
    "(STATS), run `python docs/preset_weights.py --check`, then `--write`, "
    "and release.")

# What a launch from source tells the maintainer where the game client
# and the program's own tables part (`client_parts_text`), a section
# each, and how many lines of a section it shows before pointing at the
# tool that lists the rest.
CLIENT_PARTS_TITLE = "The game client and the program part"
CLIENT_PARTS = (
    "The game client and the program's own tables part. The program "
    "shows the client's; this is what is left to update, so that a player "
    "whose client cannot be read gets the same.\n\n%s")
CLIENT_PARTS_SHIPPED = (
    "Brought level with build %s by `python docs/client_tables.py --ship`. "
    "Review the diff before committing:")
CLIENT_PARTS_AUDIT = (
    "Where game_data's own values part from the client (`python "
    "docs/client_tables.py --audit`):")
CLIENT_PARTS_LIMITS = (
    "The Checklist's maximums, for the snapshot loaded (the constants in "
    "ui/tabs/checklist_tab.py):")
CLIENT_PARTS_PRESETS = (
    "Combatants the shipped defaults give no Gear Score preset of their "
    "own (default_settings/character_preset.json). Create one for each: "
    "docs/preset_weights.md, *Keeping it in step*:")
CLIENT_PARTS_LINES = 20
# The tool, beside the source: absent from a frozen build.
CLIENT_TOOL = Path(__file__).resolve().parent.parent / "docs" / \
    "client_tables.py"
# The tool's own summary lines, which say nothing the notice needs.
CLIENT_TOOL_SUMMARY = re.compile(
    r"build \d+: \d+ disagreement|game_data agrees with|already level with")


def ship_wanted(build, read_build, shipped_build):
    """Whether a launch brings the shipped copy level: the installed
    client a newer build than the one it was written from, and read at
    that very build -- one that would not read has nothing to ship."""
    return (isinstance(build, int) and read_build == build
            and build > (shipped_build or 0))


def client_tool_lines(option, stdout, stderr, returncode):
    """What `docs/client_tables.py <option>` printed, its own summary
    lines left out, and a line saying so where it failed."""
    lines = [line for line in stdout.splitlines()
             if line.strip() and not CLIENT_TOOL_SUMMARY.match(line)]
    if returncode:
        said = stderr.strip().splitlines()
        lines.append(f"{CLIENT_TOOL.name} {option} stopped: "
                     f"{said[-1] if said else returncode}")
    return lines


def run_client_tool(install, option):
    """The lines `docs/client_tables.py <option>` prints for `install`,
    its own summary lines left out; a line saying so where it fails.
    Blocks for as long as the tool runs: call it on a worker."""
    import perf_log
    command = [sys.executable, str(CLIENT_TOOL), option,
               "--client", str(install)]
    try:
        done = subprocess.run(
            command, capture_output=True, timeout=600,
            cwd=str(CLIENT_TOOL.parent.parent),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        perf_log.log("client_tool:FAILED", option=option, error=repr(exc))
        return [f"{CLIENT_TOOL.name} {option} did not run: {exc}"]
    return client_tool_lines(option,
                             done.stdout.decode("utf-8", "replace"),
                             done.stderr.decode("utf-8", "replace"),
                             done.returncode)


def unpreset_combatants(defaults_dir):
    """The combatants the shipped defaults give no Gear Score preset of
    their own, by name: no assignment in `character_preset.json`, or one
    to a preset `presets.json` lacks. Empty where either will not read:
    the notice is a reminder, never a launch's failure."""
    from game_data import CHARACTERS
    try:
        assigned = json.loads((Path(defaults_dir) / "character_preset.json")
                              .read_text(encoding="utf-8"))["assignments"]
        presets = json.loads((Path(defaults_dir) / "presets.json")
                             .read_text(encoding="utf-8"))["presets"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return sorted(c["name"] for rid, c in CHARACTERS.items()
                  if isinstance(c, dict) and c.get("name")
                  and assigned.get(str(rid)) not in presets)


def client_parts_text(build, shipped, audited, limits, unpreset=()):
    """The notice a launch from source raises, or None where the client
    and the program agree and every combatant ships a preset: what
    `--ship` wrote, what `--audit` lists, the Checklist's maximums for
    the snapshot loaded, and the combatants with no shipped preset
    (`unpreset_combatants`), a section each. The audit names every id's
    maximum as `Checklist <line>`, so a snapshot's own line it already
    holds is said once."""
    heard = set(audited)
    sections = []
    if shipped:
        sections.append((CLIENT_PARTS_SHIPPED % build, shipped))
    if audited:
        sections.append((CLIENT_PARTS_AUDIT, audited))
    limits = [line for line in limits if f"Checklist {line}" not in heard]
    if limits:
        sections.append((CLIENT_PARTS_LIMITS, limits))
    if unpreset:
        sections.append((CLIENT_PARTS_PRESETS, list(unpreset)))
    if not sections:
        return None
    text = []
    for heading, lines in sections:
        shown = list(lines[:CLIENT_PARTS_LINES])
        if len(lines) > len(shown):
            shown.append(f"... and {len(lines) - len(shown)} more")
        text.append(heading + "\n" + "\n".join(f"- {line}" for line in shown))
    return CLIENT_PARTS % "\n\n".join(text)
