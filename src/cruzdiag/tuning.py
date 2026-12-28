"""Settings of Windows that cause a symptom by themselves. It only reads them.

The list is closed, and has nothing that is a matter of taste. Each one is a number in the result:
1 when it is there, and 0 when it is not.
"""

import re
import winreg
from collections.abc import Callable

from cruzdiag import windows
from cruzdiag.condition import PLAN_KEY
from cruzdiag.model import Check, Context, Skipped, Step

PC, USER = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
CONTROL = r"SYSTEM\CurrentControlSet\Control"
PROXY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
MEMORY = rf"{CONTROL}\Session Manager\Memory Management"
UPDATES = r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU"
CLOCK = r"SYSTEM\CurrentControlSet\Services\W32Time\Parameters"
# Inside a power plan: the processor, and the most that it can work. Only there if it was changed.
MOST = r"54533251-82be-4824-96c1-47b60b740d00\bc5038f7-23e0-4960-96da-33abaf5935ec"
LARGEST = 1024 * 1024  # Letters. Some block lists are long.
# Without these, Windows cannot update or thinks that there is no internet. Many people block other
# addresses of Microsoft on purpose, and that breaks nothing.
NEEDED = re.compile(
    r"(?:.+\.)?(?:windowsupdate\.com|update\.microsoft\.com|delivery\.mp\.microsoft\.com"
    r"|msftconnecttest\.com)|www\.microsoft\.com|login\.live\.com|login\.microsoftonline\.com",
    re.I,
)


def _start() -> str:
    """The options that this Windows started with."""
    options = windows.values(PC, CONTROL).get("SystemStartOptions")
    if not isinstance(options, str):
        raise Skipped("windows_no_answer")
    return options.upper()


def proxy() -> bool:
    found = windows.values(USER, PROXY)
    return found.get("ProxyEnable") == 1 and bool(found.get("ProxyServer"))


def hosts() -> bool:
    """Addresses that Windows needs, in the file that sends a name to another place."""
    try:
        path = windows.SYSTEM / "drivers" / "etc" / "hosts"
        with open(path, encoding="utf-8-sig", errors="replace") as file:
            lines = file.read(LARGEST).splitlines()
    except FileNotFoundError:
        return False
    except OSError as error:
        raise Skipped("windows_no_answer") from error
    names = (name for line in lines for name in line.partition("#")[0].split()[1:])
    return any(NEEDED.fullmatch(name) for name in names)


def no_page_file() -> bool:
    found = windows.values(PC, MEMORY).get("PagingFiles")
    if not isinstance(found, list):
        raise Skipped("windows_no_answer")
    return not any(found)


def no_updates() -> bool:
    return windows.values(PC, UPDATES).get("NoAutoUpdate") == 1


def slow_processor() -> bool:
    plan = windows.values(PC, PLAN_KEY).get("ActivePowerScheme")
    if not isinstance(plan, str):
        raise Skipped("windows_no_answer")
    most = windows.values(PC, rf"{PLAN_KEY}\{plan}\{MOST}").get("ACSettingIndex")
    return type(most) is int and most < 100


def boot_limits() -> bool:
    return bool(re.search(r"\b(?:NUMPROC|TRUNCATEMEMORY|REMOVEMEMORY)\s*=", _start()))


def safe_mode() -> bool:
    return "SAFEBOOT" in _start()


def no_clock() -> bool:
    return windows.values(PC, CLOCK).get("Type") == "NoSync"


SETTINGS: dict[str, Callable[[], bool]] = {
    "safe_mode": safe_mode,
    "boot_limits": boot_limits,
    "no_page_file": no_page_file,
    "slow_processor": slow_processor,
    "proxy": proxy,
    "hosts": hosts,
    "no_updates": no_updates,
    "no_clock": no_clock,
}


def check_settings(context: Context) -> Check:
    found: dict[str, int] = {}
    for name, ask in SETTINGS.items():
        try:
            found[name] = int(ask())
        except Skipped:  # One that Windows does not give must not lose the others.
            continue
    if not found:
        raise Skipped("windows_no_answer")
    if not any(found.values()):
        return Check("windows_settings", "settings_fine", "ok", {"n": len(found)})
    values = {name: found.get(name, 0) for name in SETTINGS}
    return Check(
        "windows_settings", "settings_found", "warning", {"n": sum(found.values()), **values}
    )


STEP = Step("windows_settings", check_settings, seconds=0.1, limit=10)
