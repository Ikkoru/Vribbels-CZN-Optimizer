"""The mitmproxy probe tells a slow mitmdump from a broken one.

`mitmdump --version` imports all of mitmproxy before it answers, and on
a machine whose cores another job holds that has taken half a minute.
A probe that waits a few seconds and calls the silence "not working"
sends the user looking for a fault that is not there, and locks Start
Capture on a capture that would have run. Nothing on screen tells the
two apart, so it is held here: `capture.check_mitmproxy` driven with
`subprocess.run` answered for it, then what Setup Status and both
Capture probes make of each answer.
"""

import subprocess
from types import SimpleNamespace

from ._harness import add_source_to_path

NAME = "a slow mitmproxy is told from a broken one"

PATH = "C:/mitm/mitmdump.exe"


def _answers(setup, outcome, seen):
    """`subprocess.run` replaced by one giving `outcome`: an exception
    to raise, or (returncode, stdout). `seen` collects its timeouts."""
    def run(cmd, **kwargs):
        seen.append(kwargs.get("timeout"))
        if isinstance(outcome, BaseException):
            raise outcome
        code, out = outcome
        return SimpleNamespace(returncode=code, stdout=out, stderr="")
    return run


def run():
    add_source_to_path()
    from capture import setup
    from views import capture as capture_view
    from views import setup as setup_view

    out = []
    real = (setup.subprocess.run, setup.find_mitmdump)
    cases = (
        ("answered", (0, "Mitmproxy: 12.2.3\nPython: 3.14"), setup.MITMPROXY_OK,
         "green", True),
        ("timed out",
         subprocess.TimeoutExpired([PATH], setup.MITMDUMP_VERSION_TIMEOUT_S),
         setup.MITMPROXY_SLOW, "yellow", True),
        ("failed", (1, ""), setup.MITMPROXY_BROKEN, "red", False),
        ("could not start", OSError("no such file"), setup.MITMPROXY_BROKEN,
         "red", False),
    )
    try:
        setup.find_mitmdump = lambda: PATH
        for name, outcome, state, colour, usable in cases:
            seen = []
            setup.subprocess.run = _answers(setup, outcome, seen)
            found = setup.check_mitmproxy()
            if found.state != state:
                out.append(f"mitmdump that {name} reads as {found.state!r}, "
                           f"not {state!r}.")
            text, tone = setup_view.mitmproxy_status(found)
            if tone != colour:
                out.append(f"Setup Status says {text!r} in {tone} for a "
                           f"mitmdump that {name}, not {colour}.")
            status = setup.check_prerequisites()
            if status.has_mitmproxy != usable:
                out.append(f"for a mitmdump that {name}, the Capture probe "
                           f"{'locks' if usable else 'unlocks'} Start "
                           f"Capture.")
            if seen and seen[0] != setup.MITMDUMP_VERSION_TIMEOUT_S:
                out.append(f"mitmdump is given {seen[0]} s to answer, not "
                           f"`MITMDUMP_VERSION_TIMEOUT_S`'s "
                           f"{setup.MITMDUMP_VERSION_TIMEOUT_S}.")
        setup.subprocess.run = _answers(setup, cases[0][1], [])
        if setup.check_mitmproxy().version != "12.2.3":
            out.append("the version is not read off `Mitmproxy: 12.2.3`.")
        setup.find_mitmdump = lambda: None
        if setup.check_mitmproxy().state != setup.MITMPROXY_MISSING:
            out.append("no mitmdump found does not read as missing.")
    finally:
        setup.subprocess.run, setup.find_mitmdump = real
    if setup.MITMDUMP_VERSION_TIMEOUT_S < 60:
        out.append(f"mitmdump is given {setup.MITMDUMP_VERSION_TIMEOUT_S} s; "
                   f"it has taken half a minute on a busy machine.")
    slow = capture_view.MITMPROXY_LINES.get(setup.MITMPROXY_SLOW, "")
    if not slow.startswith("[!]"):
        out.append(f"the Capture Log's line for a slow mitmdump is {slow!r}: "
                   f"a warning, not an error, since the capture can start.")
    for state in (setup.MITMPROXY_MISSING, setup.MITMPROXY_BROKEN):
        if not capture_view.MITMPROXY_LINES.get(state, "").startswith("[X]"):
            out.append(f"the Capture Log has no error line for a mitmdump "
                       f"{state}.")
    out.extend(_capture_probes(setup, capture_view))
    return out


def _capture_probes(setup, capture_view):
    """Each Capture tab's probe, run as a plain function on a stand-in
    for the tab, over each state: a slow mitmdump unlocks Start Capture
    with its warning said, a broken or missing one locks it."""
    import importlib
    out = []
    manager = SimpleNamespace(is_capturing=lambda: False,
                              remove_hosts_redirect=lambda: False)
    for toolkit, module_name in (("Tk", "ui.tabs.capture_tab"),
                                 ("Qt", "ui_qt.capture_tab")):
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            out.append(f"the {toolkit} Capture tab could not be imported: "
                       f"{exc}")
            continue
        real = module.check_prerequisites
        try:
            for state, ready in ((setup.MITMPROXY_SLOW, True),
                                 (setup.MITMPROXY_BROKEN, False),
                                 (setup.MITMPROXY_MISSING, False)):
                usable = state == setup.MITMPROXY_SLOW
                module.check_prerequisites = lambda u=usable, s=state: (
                    setup.PrerequisiteStatus(
                        is_admin=True, has_mitmproxy=u,
                        mitmproxy_version=None, has_certificate=True,
                        certificate_path=None, mitmproxy_state=s))
                said = []

                def log(msg, tag=None, said=said):
                    said.append((msg, tag))

                tab = SimpleNamespace(
                    manager=manager, capture_log_msg=log,
                    context=SimpleNamespace(capture_manager=manager),
                    _client_found=lambda: True,
                    _resolve=lambda _log: {"game.example": "203.0.113.1"},
                    _resolve_with_retries=lambda: {
                        "game.example": "203.0.113.1"})
                if toolkit == "Tk":
                    got = module.CaptureTab._run_capture_probe(tab)
                else:
                    got = module.CaptureTab._run_probe(tab, log)
                line = capture_view.MITMPROXY_LINES[state]
                if bool(got) != ready:
                    out.append(f"the {toolkit} Capture probe "
                               f"{'unlocks' if got else 'locks'} Start "
                               f"Capture for a mitmdump {state}.")
                if not any(msg == line for msg, _tag in said):
                    out.append(f"the {toolkit} Capture probe never says "
                               f"{line!r} for a mitmdump {state}: it said "
                               f"{[m for m, _t in said]}.")
        finally:
            module.check_prerequisites = real
    return out


FAULTS = [
    ("a timeout read as broken",
     "capture.setup:check_mitmproxy",
     "        return MitmproxyCheck(MITMPROXY_SLOW, path=path)\n",
     "        return MitmproxyCheck(MITMPROXY_BROKEN, path=path)\n",
     "reads as 'broken'"),
    ("the old five seconds",
     "capture.setup:check_mitmproxy",
     "            timeout=timeout, stdin=subprocess.DEVNULL, check=False,\n",
     "            timeout=5, stdin=subprocess.DEVNULL, check=False,\n",
     "is given 5 s"),
    ("a slow mitmdump locks Start Capture",
     "capture.setup:check_prerequisites",
     "    has_mitmproxy = mitmproxy.state in (MITMPROXY_OK, MITMPROXY_SLOW)\n",
     "    has_mitmproxy = mitmproxy.state == MITMPROXY_OK\n",
     "locks Start"),
    ("a slow mitmdump said in red",
     "views.setup:mitmproxy_status",
     "    if found.state == MITMPROXY_SLOW:\n",
     "    if False:\n",
     "Setup Status says"),
    ("the Qt probe calls a slow mitmdump missing",
     "ui_qt.capture_tab:CaptureTab._run_probe",
     "        if status.mitmproxy_state == MITMPROXY_SLOW:\n"
     "            log(view.MITMPROXY_LINES[MITMPROXY_SLOW], \"warning\")\n",
     "        if False:\n            pass\n",
     "Qt Capture probe never says"),
    ("the Tk probe locks on a slow mitmdump",
     "ui.tabs.capture_tab:CaptureTab._run_capture_probe",
     "        if not status.has_mitmproxy:\n",
     "        if status.mitmproxy_state != \"ok\":\n",
     "Tk Capture probe locks"),
    ("a broken mitmdump unlocks Start Capture",
     "capture.setup:check_prerequisites",
     "    has_mitmproxy = mitmproxy.state in (MITMPROXY_OK, MITMPROXY_SLOW)\n",
     "    has_mitmproxy = mitmproxy.state != MITMPROXY_MISSING\n",
     "unlocks Start"),
]
