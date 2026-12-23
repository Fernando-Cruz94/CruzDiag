"""Services that Windows needs. Technician only and Advanced level. It only reads their state.

Many automatic services stop by themselves on a healthy PC, so only a closed list is checked.
The sound has its own check, and the antivirus and the firewall are not here.
"""

import psutil

from cruzdiag import windows
from cruzdiag.crash import log
from cruzdiag.model import Check, Context, Skipped, Step

# Always running on a healthy PC.
RUNNING = (
    "RpcSs",
    "PlugPlay",
    "Power",
    "EventLog",
    "ProfSvc",
    "Schedule",
    "Winmgmt",
    "CryptSvc",
    "nsi",
    "Dhcp",
    "Dnscache",
    "LanmanWorkstation",
)
# Windows starts these when it needs them, so they only matter when they are turned off.
ON_DEMAND = ("wuauserv", "UsoSvc", "BITS", "TrustedInstaller", "msiserver")


def ask(name: str) -> tuple[str, str, str]:
    """Name for people, state and startup type of a service."""
    service = psutil.win_service_get(name)
    return service.display_name(), service.status(), service.start_type()


def _read() -> list[tuple[str, str]]:
    """(name, problem) of the services with one. The problem is ``stopped`` or ``disabled``."""
    found = []
    for name in (*RUNNING, *ON_DEMAND):
        try:
            shown, state, start = ask(name)
        except psutil.NoSuchProcess:  # Someone removed it from this Windows.
            shown, state, start = name, "stopped", "disabled"
        except (psutil.Error, OSError) as error:
            log.warning("services not read: %s", type(error).__name__)
            raise Skipped("windows_no_answer") from error
        # One that is still starting is neither running nor stopped.
        if name in RUNNING and state in ("stopped", "paused"):
            found.append((shown, "stopped"))
        elif name in ON_DEMAND and start == "disabled" and state != "running":
            found.append((shown, "disabled"))
    return found


def check_services(context: Context) -> Check:
    found = _read()
    context.facts["services"] = {"problems": found}
    if not found:
        total = len(RUNNING) + len(ON_DEMAND)
        return Check("services", "services_fine", "ok", {"n": total})
    stopped = sum(problem == "stopped" for _, problem in found)
    values = {"stopped": stopped, "off": len(found) - stopped}
    return Check("services", "services_wrong", "critical" if stopped else "warning", values)


def problems(facts: dict) -> list[tuple[str, str]]:
    """What the scan already read, for the screen."""
    return windows.known(facts, "services", "problems")


STEP = Step("services", check_services, seconds=0.2, limit=10)
