"""Whether a newer release is out: the GitHub request, the version
comparison, what a check records, and the launch notice's words.

No toolkit: the Tk shell's `ui/update_check.py` and the Qt shell's
`ui_qt/main_window.py` both build their notice and panel on these.

A background thread runs `fetch_latest`, which fetches
    https://api.github.com/repos/<repo>/releases/latest
with urllib -- no third-party dependency -- and parses the JSON.

The last result is persisted through the settings manager under
`update_latest_version` and `update_last_checked` (`record_result`), so
a panel populates on the next launch without a network round trip.

**Ignore Until Updated** stores this build's version under
`IGNORE_KEY`, and a launch of that same version makes no request at all
(`startup_check_due`). A different version, newer or older, checks
again.

Version comparison
==================
`packaging` is third-party, so the comparison here is a naive tuple of
the dot-separated numeric prefix. **The prefix has to be extracted
first**: this fork's own version string reads
`v1.0.0 (forked from v1.7.0)`, and splitting that on `.` attaches
` (forked from v1` to the third component -- which compares as newer
than itself and reports a phantom update.

**A pre-release sorts below the release of its own number**: `2.7.1-beta`
is older than `2.7.1`, so whoever runs the beta hears of the finished
version. A pre-release is a word joined to the number (`-beta`,
`_beta2`, `rc1`); what follows a space is not part of the version.
Do not compare or show `version_core` alone: it reads the two as one
version, and a beta's user is told they are up to date. GitHub leaves a
release marked as a pre-release out of `releases/latest`, so nobody is
told of a beta.
"""

import json
import urllib.error
import urllib.request
from datetime import datetime

# GitHub releases endpoint for this fork. Replace the slug if the fork
# ever migrates -- everything else here flows from this constant.
GITHUB_REPO = "Ikkoru/Vribbels-CZN-Optimizer"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_HTML_URL = f"https://github.com/{GITHUB_REPO}/releases"

def version_core(version: str) -> str:
    """The numeric `x.y.z` core of a version string.

    Drops a leading `v` and stops at the first character that is
    neither a digit nor a dot, which is what makes
    `v1.0.0 (forked from v1.7.0)` compare equal to a tag of `1.0.0`.
    """
    if not version:
        return ""
    out = []
    for char in version.lstrip("vV").strip():
        if char.isdigit() or char == ".":
            out.append(char)
        else:
            break
    return "".join(out).rstrip(".")


def version_name(version: str) -> str:
    """A version as it is shown and told from another: the number and
    its pre-release word, without the leading `v` or the fork's note.
    `v2.7.1-beta (forked from v1.7.0)` is `2.7.1-beta`."""
    words = (version or "").lstrip("vV").split()
    return words[0] if words else ""


def is_newer(latest: str, current: str) -> bool:
    """True where `latest` is a higher version than `current`.

    Anything unparseable is not newer: an update the program cannot be
    sure of is one it should not announce.
    """
    def parts(version):
        core = version_core(version)
        out = []
        for piece in core.split("."):
            if not piece.isdigit():
                break
            out.append(int(piece))
        # The release itself after every pre-release of its number;
        # those by their word, then its number (`beta2` over `beta`).
        word = version_name(version)[len(core):].strip("-_.").lower()
        name = word.rstrip("0123456789").rstrip("-_.")
        digits = word[len(name):].strip("-_.")
        return tuple(out), not word, name, int(digits or 0)

    try:
        return parts(latest) > parts(current)
    except Exception:                       # noqa: BLE001
        return False


# The readings Update Status' value column is held wide enough for, in
# both shells, so the panel keeps one width whatever it shows. The
# widest of `format_age`'s answers; each shell adds this build's own
# version as an up-to-date check shows it. A reading wider than all of
# them widens the panel, and Client Status beside it gives the width up.
RESERVED_READINGS = ("999 days ago", "59 minutes ago", "59 seconds ago")


def format_age(iso_ts: str) -> str:
    """An ISO timestamp as a relative age, or `Never`."""
    if not iso_ts:
        return "Never"
    try:
        when = datetime.fromisoformat(iso_ts)
    except (ValueError, TypeError):
        return "Never"
    seconds = int((datetime.now() - when).total_seconds())
    if seconds < 30:
        return "Just now"
    if seconds < 60:
        return f"{seconds} seconds ago"
    if seconds < 3600:
        minutes = seconds // 60
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    if seconds < 86400:
        hours = seconds // 3600
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = seconds // 86400
    return f"{days} day{'s' if days != 1 else ''} ago"


def current_version() -> str:
    """This build's version string, or "" where there is none."""
    try:
        from version import __version__
        return str(__version__)
    except ImportError:
        return ""


def fetch_latest() -> dict:
    """The latest release's tag, from GitHub: `{"ok": True, "latest":
    tag}`, or `{"ok": False, "error": why}`. Blocks for up to the
    request's timeout, so it runs on a worker."""
    try:
        request = urllib.request.Request(
            RELEASES_API_URL,
            headers={
                "Accept": "application/vnd.github+json",
                # The API requires a UA and urllib sets none.
                "User-Agent": "Vribbels-CZN-Optimizer",
            },
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        tag = (data.get("tag_name") or "").strip()
        if not tag:
            return {"ok": False, "error": "No tag_name in response"}
        return {"ok": True, "latest": tag}
    except urllib.error.HTTPError as exc:
        # 404 is "this repo has published no releases", which is a
        # different answer from a server that failed.
        return {"ok": False, "error": (
            "No releases published yet on this repo" if exc.code == 404
            else f"HTTP {exc.code}")}
    except urllib.error.URLError as exc:
        return {"ok": False, "error": f"Network: {exc.reason}"}
    except Exception as exc:                # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def record_result(settings_manager, result):
    """Persist a finished check and return what the panel renders from
    it: `(latest, checked_at, error)`.

    **The cached version is not cleared by a failure.** A check that
    could not reach GitHub says nothing about what the last one found,
    and blanking it would read as "no release exists".
    """
    now_iso = datetime.now().isoformat()
    if settings_manager is not None:
        settings_manager.set("update_last_checked", now_iso)
    if result.get("ok"):
        latest = (result.get("latest") or "").lstrip("vV")
        if settings_manager is not None:
            settings_manager.set("update_latest_version", latest)
        return latest, now_iso, None
    cached = (settings_manager.get("update_latest_version")
              if settings_manager is not None else None)
    return cached, now_iso, result.get("error") or "Unknown error"


# The settings key "Ignore Until Updated" writes: the version that was
# running when it was chosen.
IGNORE_KEY = "update_ignored_in"

NOTICE_TITLE = "Update available"

# The notice's three choices, as the buttons read.
OPEN_TEXT = "Open Releases Page"
LATER_TEXT = "Ignore This Time"
IGNORE_TEXT = "Ignore Until Updated"


def startup_check_due(settings_manager, current) -> bool:
    """Whether this launch checks for an update: not where the user
    chose to ignore updates while running this same version."""
    if settings_manager is None:
        return True
    ignored = settings_manager.get(IGNORE_KEY) or ""
    return not (ignored and current
                and version_name(ignored) == version_name(current))


def notice_text(latest, current) -> str:
    """The notice's words for a release `latest` over this `current`."""
    return (f"Version {version_name(latest)} has been released.\n"
            f"You have version {version_name(current)}.")
