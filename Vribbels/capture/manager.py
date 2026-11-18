"""
Capture orchestration manager for CZN game data interception.
Handles proxy lifecycle, hosts file modification, and data capture coordination.
"""

import subprocess
import threading
import socket
import ipaddress
import re
import ctypes
import sys
import os
import json
import time
from pathlib import Path
from collections.abc import Callable

from . import hosts, job
from .constants import PROXY_PORT, GAME_PORT, HOSTS_PATH
from .setup import find_mitmdump


class CaptureError(Exception):
    """Raised when capture operations fail."""


# The markers around the redirect block in the hosts file; the block and
# everything done to it are `capture/hosts.py`'s.
HOSTS_BLOCK_START = hosts.BLOCK_START
HOSTS_BLOCK_END = hosts.BLOCK_END


def hosts_backups_dir(base) -> Path:
    """Where a rewrite of the hosts file in place keeps its copy and its
    marker: `settings/backups/` under the user-data folder `base`."""
    return Path(base) / "settings" / "backups"


def is_loopback_address(ip: str) -> bool:
    """True for any address that points back at this machine.

    A loopback answer to a game-server lookup is never legitimate: it
    means the redirect in the hosts file is what answered the query.
    Unparseable input counts as not-loopback -- the caller's own error
    handling is better placed to deal with a malformed address.
    """
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


# What the addon prints on every save. **Two copies of one literal**:
# the addon is a generated script and cannot import from here, so the
# reader below carries its own. `checks/check_addon_template.py` holds
# them equal -- drift means the app silently stops reloading.
SAVE_MARKER = "[SYNC] saved"

# The same for the Gacha History's file, which refreshes only its own
# tab. Held equal to the addon's by the same check.
GACHA_MARKER = "[SYNC] gacha"

# The same for the Event the player stands on, which follows it. Held
# equal to the addon's by the same check.
EVENT_MARKER = "[SYNC] event"

# The same for a login, which holds the app's reload until the login's
# saves stop. Held equal to the addon's by the same check.
LOGIN_MARKER = "[SYNC] login"

# The same for a Substat Readjustment's deal, its Before and After as
# JSON after the marker, or nothing once one is kept. Held equal to the
# addon's by the same check.
READJUST_MARKER = "[SYNC] readjust"

# What opens the timing the addon puts after a line under Debug WS:
# when the request went out, when its reply came in, when the line was
# printed. The reader takes it off before anything else reads the line;
# the Capture Log turns it into the delays between. Held equal to the
# addon's by the same check.
LAG_MARKER = " [@lag "
_LAG_TRAILER = re.compile(re.escape(LAG_MARKER)
                          + r"([0-9.]*),([0-9.]+),([0-9.]+)\]$")


def split_lag(line):
    """(line, stamp): the line without its timing, and the timing.

    `stamp` is None where the line carries none, else epoch seconds for
    `sent` (None where no request is known -- a message the server
    pushed), `got`, `said`, and `read`, the moment this took it off the
    pipe.
    """
    found = _LAG_TRAILER.search(line)
    if found is None:
        return line, None
    return line[:found.start()], {
        "sent": float(found.group(1)) if found.group(1) else None,
        "got": float(found.group(2)), "said": float(found.group(3)),
        "read": time.time()}

# What says this is a working copy rather than a released build, and so
# that the developer tooling may run. The `zRUN*.bat` launchers set it;
# a frozen exe has no way to, which is the point -- a user's capture
# behaves exactly as it did before any of that tooling existed.
#
# **Not a setting.** One in `settings.json` would ship to everyone and
# want explaining, and the thing it guards is of no use to anybody who
# is not reading the wire.
MAINTAINER_ENV = "VRIBBELS_DEV"


def _addon_path():
    """Beside this file from source; under the bundle's `capture/` when
    frozen, where `zCreate exe.bat` ships it as data, since nothing
    imports it for PyInstaller to find."""
    bundle = getattr(sys, "_MEIPASS", None)
    folder = Path(bundle) / "capture" if bundle else Path(__file__).parent
    return folder / "addon.py"


# A module attribute, read at each call, so a check's fault can point it
# at a broken copy (`checks/faults.py`, its text modules).
ADDON_PATH = _addon_path()


def addon_source() -> str:
    """The capture addon's source: the script `_generate_addon_script`
    writes, before the constants appended to it. mitmdump runs it in
    its own Python, so the program never imports it."""
    try:
        return ADDON_PATH.read_text(encoding="utf-8")
    except OSError as e:
        raise CaptureError(
            f"The capture addon is missing: {ADDON_PATH} ({e})") from e


class CaptureManager:
    """
    Manages the complete capture workflow:
    - Proxy server lifecycle
    - Hosts file modification/restoration
    - Game server resolution
    - Data capture coordination
    """

    def __init__(
        self,
        output_folder: Path,
        log_callback: Callable[[str, str | None], None],
        status_callback: Callable[[str], None] | None = None,
        live_update_callback: Callable[[], None] | None = None
    ):
        """
        Initialize the capture manager.

        Args:
            output_folder: Directory to save captured JSON files
            log_callback: Function(message, tag) for logging (tag can be None, "success", "error", "warning", "info")
            status_callback: Optional function(status) for status updates
            live_update_callback: Optional function() called when data changes (for auto-reload)
        """
        self.output_folder = Path(output_folder)
        self.output_folder.mkdir(parents=True, exist_ok=True)

        self.log_callback = log_callback
        self.status_callback = status_callback
        self.live_update_callback = live_update_callback
        # Called with a region_id, or "conflict" when two servers
        # answer in one session. Set by the Capture tab.
        self.region_callback = None
        # Called when the addon has written the Gacha History's file.
        # Set by the main window; runs on the proxy-reader thread.
        self.gacha_update_callback = None
        # The Event the player stands on, as the addon last said, and
        # what is called when that moves: likewise.
        self.chaos_event = None
        self.event_update_callback = None
        # A Substat Readjustment's deal, as `_set_readjust` keeps it, and
        # who hears of it.
        self.readjust_deal = None
        self.readjust_callback = None
        # Called when the addon says the game logged in: likewise.
        self.login_callback = None

        self.capturing = False
        self.proxy_process = None
        # The Job Object holding the proxy (`capture/job.py`): while
        # this process holds the handle the proxy lives, and when this
        # process ends, however it ends, the proxy ends with it.
        self._proxy_job = None
        # The hosts file, and the folder a rewrite in place copies it to
        # first (`capture/hosts.py`). Attributes so a check can point
        # them at scratch.
        self.hosts_path = HOSTS_PATH
        self.hosts_backups = hosts_backups_dir(Path(output_folder).parent)
        # Wall clock at the moment the proxy was launched. A snapshot
        # older than this belongs to an EARLIER session, which is the
        # difference between "this run captured nothing" and "this run
        # captured what you see". None while not capturing.
        self._session_started_at = None
        self.game_server_ips = {}
        # host -> region_id, filled by resolve_game_server. The addon
        # routes each connection by the hostname the client asked for,
        # so this is what tells it which region that hostname is.
        self.host_regions = {}
        self.original_hosts_content = None
        # Last region OBSERVED, for the readout to open on. Nothing
        # about a capture depends on it: both regions are redirected
        # and the addon routes per connection.
        self.current_region = None
        # Mirrors the debug_mode flag of the current capture session
        # (set by start_capture). The output reader uses it to decide
        # whether WebSocket ping/pong keepalive lines reach the log.
        self._debug_mode = False

        # Upgrade log lines from the addon arrive tagged with [pid=N] so
        # the main app can find the upgraded fragment and append its new
        # Highest Pot. range. We hold those lines here instead of forwarding
        # them straight to log_callback; the main app drains the queue
        # after the post-upgrade reload finishes and emits the augmented
        # version. Thread-safe by design (proxy reader thread puts; main
        # thread gets). Each item is (line, stamp) -- see `split_lag`.
        import queue as _queue  # avoid polluting module namespace
        self.pending_upgrade_lines = _queue.Queue()

    def is_capturing(self) -> bool:
        """Check if currently capturing."""
        return self.capturing

    def get_latest_capture(self) -> Path | None:
        """Most recent snapshot on disk, from ANY session, or None."""
        files = list(self.output_folder.glob("memory_fragments_*.json"))
        return max(files, key=lambda f: f.stat().st_mtime) if files else None

    def _drop_empty_debug_logs(self):
        """Remove the debug logs THIS session opened and never wrote to.

        The addon opens its log as it loads, before any traffic, and
        the proxy is terminated rather than shut down, so the addon's
        own `done()` never runs to tidy up: a capture that saw nothing
        left a 0-byte `websocket_debug_*.jsonl.gz` behind every time.
        Only empty files and only this session's, by the same
        watermark `get_session_capture` reads -- a log holding a single
        line is a record.
        """
        if self._session_started_at is None:
            return
        for path in self.output_folder.glob("websocket_debug_*.jsonl.gz"):
            try:
                stat = path.stat()
                if (stat.st_size == 0
                        and stat.st_mtime >= self._session_started_at - 1):
                    path.unlink()
                    self.log_callback(
                        "Removed %s: the capture wrote nothing to it."
                        % path.name)
            except OSError:
                # Held by something else, or gone already: it stays.
                continue

    def get_session_capture(self) -> Path | None:
        """The snapshot THIS capture session wrote, or None.

        `get_latest_capture` answers a different question, and using it
        to report a result is how a capture that recorded nothing came
        to announce the previous run's file as its own -- with a success
        line and no hint that the proxy had seen no traffic. That is the
        shape a wrong Server Region takes: the hosts redirect points at
        a hostname the game never contacts, so nothing reaches the proxy.

        One second of slack because some filesystems keep mtime only to
        the second, so a snapshot written in the same second the proxy
        started can carry a timestamp just below the watermark.
        """
        if self._session_started_at is None:
            return None
        latest = self.get_latest_capture()
        if latest is None:
            return None
        return latest if (latest.stat().st_mtime
                          >= self._session_started_at - 1) else None

    def _read_detected_region(self, capture_file: Path) -> str | None:
        """Read detected_region from capture file."""
        import json
        try:
            with open(capture_file, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("detected_region")
        except Exception:
            return None

    def open_snapshots_folder(self):
        """Open snapshots folder in file explorer."""
        self.output_folder.mkdir(exist_ok=True)
        if sys.platform == "win32":
            os.startfile(self.output_folder)
        else:
            subprocess.run(["xdg-open", str(self.output_folder)], check=False)  # noqa: S607 -- not Windows, never elevated

    def set_region(self, region_id: str):
        """Deprecated: the region is observed, not chosen.

        Every region is redirected during a capture and the addon routes
        each connection to its own server, so there is nothing here to
        select. Kept as a no-op because losing it would break any caller
        not updated in the same edit; `detected_region` on the snapshot
        is the answer now.
        """
        return

    def resolve_game_server(self):
        """Resolve EVERY region's hostnames to IP addresses.

        Both regions are redirected during a capture, so both have to be
        resolved before the redirect is written -- once the hosts block
        is in place, the answer for either is 127.0.0.1.

        Fills `game_server_ips` (host -> ip) and `host_regions`
        (host -> region_id), which together are what the addon routes on.
        """
        from .constants import SERVERS
        self.game_server_ips = {}
        self.host_regions = {}
        for region_id, server_config in SERVERS.items():
            for host in server_config.hosts:
                try:
                    ip = socket.gethostbyname(host)
                except socket.gaierror:
                    continue
                self.game_server_ips[host] = ip
                self.host_regions[host] = region_id

    def resolved_to_loopback(self) -> bool:
        """True if any resolved game-server address points at this machine.

        Which can only mean the redirect in the hosts file answered the
        lookup. Taking such an address at face value would give mitmdump
        itself as its own upstream, and every request the game made would
        be forwarded back into the proxy in an endless loop.
        """
        return any(is_loopback_address(ip)
                   for ip in self.game_server_ips.values())

    def modify_hosts_file(self) -> str:
        """
        Modify Windows hosts file to redirect game traffic to local proxy.

        Returns:
            The hosts file content without the redirect block

        Raises:
            CaptureError: If hosts file modification fails
        """
        try:
            # Take out any redirect an earlier run left behind before
            # adding this one. Accepting a file that already carries one
            # leaves its contents unverified, and leaves it free to
            # answer the game-server lookup that decides the proxy's
            # upstream (see remove_hosts_redirect).
            self.remove_hosts_redirect()
            content = hosts.read(self.hosts_path)

            # Redirect EVERY region, not just a selected one: which
            # server the game talks to is the game's choice, and
            # redirecting only one meant a game on the other never
            # passed through the proxy at all -- a silent no-capture.
            # The addon sends each connection on to its own region.
            # **Appended**, so nothing already in the file is written.
            from .constants import SERVERS
            hosts.add(self.hosts_path, self._game_hosts(SERVERS))

            self._flush_dns()

            return content

        except (CaptureError, OSError) as e:
            raise CaptureError(f"Failed to modify hosts file: {e}") from e

    @staticmethod
    def _game_hosts(servers):
        return [host for server_config in servers.values()
                for host in server_config.hosts]

    def _flush_dns(self):
        """Drop the OS resolver cache so a hosts-file edit takes effect.

        Failure is reported rather than swallowed: a cache still holding
        the pre-edit answer is one of the ways a lookup can keep
        resolving to the wrong address after the file itself is correct.

        Carries a timeout, a closed stdin and CREATE_NO_WINDOW like every
        other external call in this program -- without the last one a
        console window flashes over the UI.
        """
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(
                subprocess, "CREATE_NO_WINDOW", 0
            )
        try:
            # System32's, by full path: the program runs elevated, and a
            # bare name is looked for in its own folder first.
            ipconfig = os.path.join(os.environ.get("SYSTEMROOT", "C:/Windows"),
                                    "System32", "ipconfig.exe")
            result = subprocess.run(
                [ipconfig, "/flushdns"],
                capture_output=True,
                text=True,
                timeout=10,
                stdin=subprocess.DEVNULL,
                **kwargs,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as e:
            self.log_callback(f"Could not flush the DNS cache: {e}", "warning")
            return
        if result.returncode != 0:
            self.log_callback(
                f"Could not flush the DNS cache (exit {result.returncode})",
                "warning",
            )

    def remove_hosts_redirect(self) -> bool:
        """Take the game-server redirect out of the hosts file.

        Returns True if a redirect block was there and has been removed,
        False if the file was already clean. Only the marked block is
        touched; the rest of the file is preserved as-is.

        Worth calling before any lookup that has to reach the real
        server, not just when winding a capture down: a block left behind
        by a run that ended without removing it (a crash, or the process
        being killed) makes every game-server lookup answer with this
        machine, and the game itself unable to connect at all.

        Raises:
            CaptureError: If the file can't be read, or carries a block
                that can't be removed (no administrator rights, for
                instance). Callers that only want best-effort cleanup
                should use restore_hosts_file instead.
        """
        from .constants import SERVERS
        try:
            removed = hosts.remove(
                self.hosts_path, self._game_hosts(SERVERS),
                self.hosts_backups,
                lambda line: self.log_callback(line, "warning"))
        except hosts.HostsError as e:
            raise CaptureError(str(e)) from e
        except OSError as e:
            raise CaptureError(
                "A capture redirect left in the hosts file could not be "
                f"removed: {e}\n\nEditing it needs Administrator rights."
            ) from e
        if not removed:
            return False
        self._flush_dns()
        return True

    def restore_hosts_file(self):
        """
        Restore Windows hosts file to original state.
        Removes CZN-CAPTURE entries added by modify_hosts_file().
        """
        try:
            self.remove_hosts_redirect()
        except CaptureError as e:
            self.log_callback(f"Failed to restore hosts: {e}", "error")

    def _find_dictionary_path(self) -> Path | None:
        """The zstd dictionary the addon decompresses with, or None.

        The program's own copy: beside the source in a source run, in
        the bundle in a frozen build. The addon reads the source copy
        where it lies. A frozen build's bundle is a temporary folder
        the addon is not meant to reach, so it reads a copy beside the
        snapshots instead -- **refreshed whenever its bytes differ from
        the bundle's**. Kept whenever one existed, a copy made by an
        older release would outlive every newer dictionary shipped
        after it.
        """
        import shutil
        dict_name = "zstd_dictionary.bin"
        shipped = Path(getattr(sys, "_MEIPASS", "")
                       or Path(__file__).resolve().parent.parent) / dict_name
        if not getattr(sys, "frozen", False):
            return shipped if shipped.exists() else None
        dest = self.output_folder / dict_name
        if not shipped.exists():
            return dest if dest.exists() else None
        try:
            if (not dest.exists()
                    or dest.read_bytes() != shipped.read_bytes()):
                shutil.copy2(shipped, dest)
            return dest
        except OSError:
            return shipped

    def _generate_addon_script(self, debug_mode: bool = False) -> Path:
        """
        Generate temporary addon script with configured output directory.

        Args:
            debug_mode: If True, enable WebSocket debug logging in addon

        Returns:
            Path to generated addon script

        Raises:
            CaptureError: If script generation fails
        """
        try:
            addon_script = self.output_folder / "_capture_addon.py"

            # **Beside the settings, not among the captures.** The
            # catalogue is a record built up over months, and the
            # snapshots folder is the one a user empties.
            #
            # **And only where the app was started by a zRUN bat**,
            # which is the maintainer's way in and not a released
            # build's. `None` here switches the whole thing off inside
            # the addon -- nothing recorded and nothing written -- so a
            # user's capture is untouched by any of it. See
            # MAINTAINER_ENV.
            catalogue_path = None
            if os.environ.get(MAINTAINER_ENV):
                catalogue_path = (self.output_folder.parent / "settings"
                                  / "wire_catalogue.json").absolute()

            # Find dictionary path
            dict_path = self._find_dictionary_path()
            dict_path_str = f'Path(r"{dict_path}")' if dict_path else "None"
            catalogue_str = (f'Path(r"{catalogue_path}")'
                             if catalogue_path else "None")

            if not dict_path:
                self.log_callback("Warning: zstd dictionary not found", "warning")

            # Build lookup dicts for live monitoring log messages
            from game_data import CHARACTERS
            from game_data.constants import EQUIPMENT_SLOTS
            from game_data.partners import PARTNERS
            from game_data.sets import named_sets, set_name

            # Every item this build can name, for the log line a reward
            # writes. Partial by nature -- the tables name what has been
            # identified -- and an id neither carries logs as itself.
            from game_data.constants import item_names as build_item_names
            # Every id this build can name, shaped rows spelled out --
            # `game_data.constants.item_names` owns that, and the
            # Checklist's shop rows read the same map. A log line
            # saying `Traces of Memory +40` is the whole point of it.
            item_names = build_item_names()

            char_names = {rid: c["name"] for rid, c in CHARACTERS.items() if c is not None}
            # Every set by the name `set_name` gives it, the client's
            # first, so a set newer than the tables logs by name too.
            set_names = {sid: set_name(sid) for sid in named_sets()}
            slot_names = {k: v.split(" ", 1)[1] if " " in v else v for k, v in EQUIPMENT_SLOTS.items()}

            # Every res_id this build can name. Units awaiting an id sit
            # under a negative placeholder key, which no banner can match.
            known_unit_ids = {rid for rid in list(CHARACTERS) + list(PARTNERS) if rid > 0}

            # hostname -> (region_id, real_ip, port). The addon reads
            # the client's SNI and sends that connection to the right
            # server, which is what lets BOTH regions be redirected at
            # once. Empty if resolution failed, in which case the addon
            # leaves mitmproxy's launch upstream alone.
            region_routes = {
                host: (self.host_regions.get(host), ip, GAME_PORT)
                for host, ip in self.game_server_ips.items()
            }

            # Where the Gacha History's file lives and what it calls
            # itself. `gacha_history.py` owns all three and reads what
            # the addon writes, so they are handed over rather than
            # spelled a second time -- and the same for the Chaos runs'
            # file, which `chaos_store.py` owns, and the base stat
            # readings', which `base_stats_store.py` owns.
            import base_stats_store
            import chaos_store
            import gacha_history

            # Each Card Skin's and pack's name as the game client gives
            # them now, which the Gacha History's file keeps beside the
            # records a capture adds (`_merge_skins`): what each was
            # called when pulled, whatever a later client calls it.
            import game_client
            card_skins, skin_packs = game_client.known_card_skins()
            skin_names = {rid: skin[0] for rid, skin in card_skins.items()
                          if skin and skin[0]}
            skin_pack_names = {pack: held[0] for pack, held
                               in skin_packs.items() if held and held[0]}

            addon_code = f'''{addon_source()}

OUTPUT_DIR = Path(r"{self.output_folder.absolute()}")
CATALOGUE_PATH = {catalogue_str}
DICT_PATH = {dict_path_str}
CHAR_NAMES = {char_names}
ITEM_NAMES = {item_names}
SET_NAMES = {set_names}
SKIN_NAMES = {skin_names}
SKIN_PACK_NAMES = {skin_pack_names}
SLOT_NAMES = {slot_names}
KNOWN_UNIT_IDS = {known_unit_ids}
REGION_ROUTES = {region_routes}
GACHA_FOLDER = {gacha_history.FOLDER!r}
GACHA_FILE = {gacha_history.CAPTURED!r}
GACHA_KIND = {gacha_history.STORE_KIND!r}
GACHA_REACH_KEEP = {gacha_history.REACH_KEEP!r}
CHAOS_FOLDER = {chaos_store.FOLDER!r}
CHAOS_FILE = {chaos_store.FILE!r}
CHAOS_KIND = {chaos_store.KIND!r}
CHAOS_OPEN = {chaos_store.OPEN_FILE!r}
BASE_FOLDER = {base_stats_store.FOLDER!r}
BASE_FILE = {base_stats_store.FILE!r}
BASE_KIND = {base_stats_store.KIND!r}

addons =[Addon(OUTPUT_DIR, dict_path=DICT_PATH, debug_mode={debug_mode},
                catalogue_path=CATALOGUE_PATH)]
'''

            # Always write the addon as UTF-8. On Windows the default
            # locale-derived encoding may be cp932 / cp949 / cp1252 etc.,
            # and any non-ASCII char in the addon or in a name appended to
            # it would otherwise crash with an UnicodeEncodeError.
            with open(addon_script, "w", encoding="utf-8") as f:
                f.write(addon_code)

            return addon_script

        except Exception as e:
            raise CaptureError(f"Failed to generate addon script: {e}") from e

    @staticmethod
    def _region_from_line(line):
        """The region a proxy line reports, or None if it reports none.

        "conflict" means a second server region answered in one
        session -- two games running at once.
        """
        if "[REGION]" in line:
            return line.split("[REGION]", 1)[1].strip() or None
        if "second server region" in line:
            return "conflict"
        return None

    def _log_line(self, line, tag, stamp):
        """Forward one of the addon's lines, with its Debug WS timing
        where it carries one. Passed only then, so a log callback that
        takes no timing keeps working."""
        if stamp is None:
            self.log_callback(line, tag)
        else:
            self.log_callback(line, tag, stamp=stamp)

    def _read_proxy_output(self):
        """
        Read proxy process output and forward to log callback.
        Runs in background thread.
        """
        if not self.proxy_process:
            return

        # Patterns to filter out (verbose mitmproxy messages)
        skip_patterns = [
            "Loading script",
            "client connect",
            "client disconnect",
            "server connect",
            "server disconnect",
            "HTTP/2 connection",
            "CONNECT",
            "WebSocket text message",
            "WebSocket binary message",
            "<<",
            ">>",
        ]

        # WebSocket ping/pong keepalive frames: pure connection-liveness
        # noise for a user, but a useful heartbeat when debugging capture
        # problems (pings stopping often precedes a dead capture) -- so
        # they're only suppressed outside debug mode.
        if not self._debug_mode:
            skip_patterns = skip_patterns + [
                "Received WebSocket ping",
                "Received WebSocket pong",
            ]

        try:
            for line in self.proxy_process.stdout:
                line = line.strip()
                if not line:
                    continue
                # Off before anything reads the line: every test below,
                # and what the log shows, is the line as the addon wrote
                # it. Only Debug WS lines carry one.
                line, stamp = split_lag(line)

                # The addon reports which server region a connection
                # actually went to; both hostnames are redirected, so
                # this is the only place the answer exists.
                #
                # Handled BEFORE the skip filter, and it returns
                # rather than falling through, because that filter
                # drops any line containing "connect" -- which the
                # two-regions warning does, in the word "connected".
                # Left below the filter it vanished entirely: no
                # readout, no log line, nothing to show why.
                region = self._region_from_line(line)
                if region is not None:
                    if self.region_callback:
                        self.region_callback(region)
                    if region == "conflict":
                        self.log_callback(f"[proxy] {line}", "error")
                    continue

                # A readjustment's deal: ahead of the skip filter, which
                # drops a line holding any of its words, and a deal's
                # JSON is not ours to vouch for.
                if line.startswith(READJUST_MARKER):
                    self._set_readjust(line[len(READJUST_MARKER):].strip())
                    continue

                # Skip verbose mitmproxy messages
                if any(pattern.lower() in line.lower() for pattern in skip_patterns):
                    continue

                # **The addon says this on every save, suppressed line
                # or not.** Consumed rather than shown: it exists so a
                # reload cannot ride on a human-readable line that is
                # skipped whenever it would repeat itself.
                if SAVE_MARKER in line:
                    if self.status_callback:
                        self.status_callback("[OK] Data Captured!")
                    if self.live_update_callback:
                        self.live_update_callback()
                    continue
                if GACHA_MARKER in line:
                    if self.gacha_update_callback:
                        self.gacha_update_callback()
                    continue
                if LOGIN_MARKER in line:
                    if self.login_callback:
                        self.login_callback()
                    continue
                if EVENT_MARKER in line:
                    self._set_chaos_event(
                        line.partition(EVENT_MARKER)[2].strip() or None)
                    continue
                if "[GACHA]" in line:
                    self._log_line(line, "info", stamp)
                    continue

                # Route live updates with info tag, everything else with default tag
                #
                # **Neither a `[LIVE]` line nor the `Saved:` line asks
                # for a reload; only the save marker above does.** A
                # `[LIVE]` line is printed while the reply is handled,
                # BEFORE the save it leads to, so a reload it asked for
                # would read the file as it was -- and an `Upgraded`
                # line drained after that would score the fragment as
                # it stood before the upgrade. Each extra ask is also a
                # whole reload on the UI thread, four to a forge, with
                # every line behind them waiting.
                if "[LIVE]" in line:
                    # Defer [LIVE] Upgraded lines: they carry a [pid=N]
                    # marker that lets the main app fill in Highest Pot.
                    # after the post-upgrade reload completes. All other
                    # [LIVE] events (Equipped / Unequipped / Swapped /
                    # Created / Deleted) log immediately as before.
                    if "[LIVE] Upgraded" in line and "[pid=" in line:
                        self.pending_upgrade_lines.put((line, stamp))
                    else:
                        self._log_line(line, "info", stamp)
                else:
                    self._log_line(line, None, stamp)

            # A proxy that died says nothing more of where the player is.
            self._set_chaos_event(None)

            # Check exit code when process ends
            if self.proxy_process:
                exit_code = self.proxy_process.poll()
                if exit_code is not None and exit_code != 0:
                    self.log_callback(f"[proxy] Process exited with code {exit_code}", "error")
        except Exception as e:
            self.log_callback(f"[proxy] Output reader error: {e}", "error")

    def _set_readjust(self, payload):
        """Keep the readjustment deal the addon passed on (`payload`,
        its JSON; empty once the player keeps one), and tell the main
        window. `readjust_callback` runs on the caller's thread, the
        proxy reader's among them."""
        try:
            deal = json.loads(payload) if payload else None
        except ValueError:
            deal = None
        self.readjust_deal = deal if isinstance(deal, dict) else None
        if self.readjust_callback:
            self.readjust_callback()

    def _set_chaos_event(self, event):
        """Keep the Event the addon says the player stands on, and tell
        the main window if it moved. `event_update_callback` runs on the
        caller's thread, the proxy reader's among them."""
        if event != self.chaos_event:
            self.chaos_event = event
            if self.event_update_callback:
                self.event_update_callback()

    def start_capture(self, debug_mode: bool = False):
        """
        Start the capture process:
        1. Check admin privileges
        2. Resolve game servers
        3. Modify hosts file
        4. Generate addon script
        5. Start mitmproxy
        6. Start background thread for output reading

        Args:
            debug_mode: If True, log all WebSocket messages to a debug file

        Raises:
            CaptureError: If capture cannot be started
        """
        # Check admin privileges
        try:
            is_admin = ctypes.windll.shell32.IsUserAnAdmin()
            if not is_admin:
                raise CaptureError(
                    "Administrator privileges required.\n\n"
                    "Please restart as Administrator."
                )
        except AttributeError:
            # Not on Windows, skip admin check
            pass

        self.log_callback("Starting capture...", None)
        self._debug_mode = bool(debug_mode)

        # Resolve game servers for current region
        # (Always re-resolve to ensure we use the correct region's servers)
        self.resolve_game_server()

        # A loopback answer means a redirect is already in the hosts file,
        # left by a run that ended without removing it. Handing that
        # address to mitmdump as its upstream would point the proxy at
        # itself, and every request the game made would loop back into it
        # forever. Clear the block and ask the OS again.
        if self.resolved_to_loopback():
            self.log_callback(
                "The game server resolves to this machine: a capture "
                "redirect is still in the hosts file. Removing it.",
                "warning",
            )
            self.remove_hosts_redirect()
            self.resolve_game_server()

        if not self.game_server_ips:
            raise CaptureError("Could not resolve game servers.")

        if self.resolved_to_loopback():
            raise CaptureError(
                "The game server still resolves to this machine.\n\n"
                "Something is redirecting it locally. Check "
                f"{self.hosts_path} for an entry pointing "
                "the game server at 127.0.0.1 and remove it."
            )

        # Get first resolved IP for upstream connection
        # (Using IP avoids circular DNS lookup through modified hosts file)
        real_ip = next(iter(self.game_server_ips.values()))

        # Modify hosts file
        try:
            self.modify_hosts_file()
            self.log_callback("Hosts file modified", "success")
        except CaptureError as e:
            raise CaptureError(f"Failed to modify hosts file: {e}") from e

        # Generate addon script
        try:
            addon_script = self._generate_addon_script(debug_mode=debug_mode)
        except CaptureError:
            self.restore_hosts_file()
            raise

        # Find mitmdump executable
        mitmdump_path = find_mitmdump()
        if not mitmdump_path:
            self.restore_hosts_file()
            raise CaptureError(
                "mitmdump not found.\n\n"
                "Please ensure mitmproxy is installed and accessible.\n"
                "Run 'pip install mitmproxy' in a terminal, or check the "
                "Setup & Settings tab."
            )

        # Build mitmdump command
        # Note: -q (quiet) removed to allow seeing errors and addon output
        cmd = [
            mitmdump_path,
            "--mode", f"reverse:https://{real_ip}:{GAME_PORT}/",
            "--listen-port", str(PROXY_PORT),
            "--ssl-insecure",
            "--set", "upstream_cert=false",
            "--set", "keep_host_header=true",
            "--set", "connection_strategy=lazy",
            "-s", str(addon_script),
        ]

        # Start proxy process
        try:
            # Hide console window on Windows
            startupinfo = None
            creationflags = 0
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                # CREATE_NO_WINDOW flag to prevent console window
                creationflags = subprocess.CREATE_NO_WINDOW

            self.proxy_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                startupinfo=startupinfo,
                creationflags=creationflags
            )
            # **Tied to this process at once.** Left to itself the proxy
            # outlives a program that is killed or crashes: still bound
            # to the port, nobody reading its pipe, and the next capture
            # unable to start. A proxy that cannot be tied still runs,
            # as it always has.
            self._proxy_job = job.kill_on_close_job()
            if (self._proxy_job is not None
                    and not job.assign(self._proxy_job,
                                       self.proxy_process.pid)):
                job.close(self._proxy_job)
                self._proxy_job = None
            threading.Thread(target=self._read_proxy_output, daemon=True).start()
        except Exception as e:
            self.log_callback(f"[X] Failed to start proxy: {e}", "error")
            self.restore_hosts_file()
            raise CaptureError(f"Failed to start proxy: {e}") from e

        # Set BEFORE the first payload can arrive, so any snapshot the
        # addon writes this session is newer than it.
        self._session_started_at = time.time()
        self.capturing = True

        if self.status_callback:
            self.status_callback("Capturing...")

        self.log_callback("Capture started! Launch the game and load into the main menu.", "success")

    def stop_capture(self) -> tuple[Path, str | None] | None:
        """
        Stop the capture process:
        1. Terminate proxy process
        2. Restore hosts file
        3. Return path to captured file

        Returns:
            Path to captured file if any, None otherwise
        """
        if not self.capturing:
            return None

        # Stop proxy
        if self.proxy_process:
            self.proxy_process.terminate()
            try:
                self.proxy_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proxy_process.kill()
            self.proxy_process = None
        # Whatever the proxy started goes with it.
        job.close(self._proxy_job)
        self._proxy_job = None

        # Restore hosts file
        self.restore_hosts_file()

        self.capturing = False
        self._drop_empty_debug_logs()
        # Nothing says where the player stands now.
        self._set_chaos_event(None)

        if self.status_callback:
            self.status_callback("[O] Stopped")

        # Only a snapshot THIS session wrote counts as a result. See
        # get_session_capture: reporting the newest file on disk made a
        # capture that recorded nothing announce the previous run's
        # file, which is how a wrong Server Region looked like success.
        captured = self.get_session_capture()
        if captured:
            detected = self._read_detected_region(captured)
            self.log_callback(f"Capture stopped. File: {captured.name}",
                              "success")
            self._session_started_at = None
            return (captured, detected)

        self._session_started_at = None
        self.log_callback(
            "Capture stopped, but nothing was captured: no game traffic "
            "reached the proxy.",
            "warning")
        return None
