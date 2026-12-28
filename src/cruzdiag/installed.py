"""Installed programs that get in the way, and the ones that arrived just before the failures.

It only reads the list that Windows shows in Installed apps. A name says what the person uses, so
the checks give counts: the names are only for the screen of the technician, and they never reach
the report or the log.
"""

import re
import winreg
from datetime import date, datetime

from cruzdiag import closings, events, windows
from cruzdiag.model import Check, Context, Skipped, Step

UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
PLACES = (
    (winreg.HKEY_LOCAL_MACHINE, UNINSTALL),
    (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    (winreg.HKEY_CURRENT_USER, UNINSTALL),
)
# Two antivirus of different makers fight for the same files. One maker can have several lines.
ANTIVIRUS = re.compile(
    r"^(360 total|avast|avg|avira|bitdefender|comodo|eset|f-secure|g ?data|kaspersky|mcafee|norton"
    r"|panda|sophos|totalav|trend micro|webroot)\b",
    re.I,
)
# Other products of the same makers, which do not watch the files.
NOT_ANTIVIRUS = re.compile(
    r"advisor|agent|anti-?track|backup|browser|clean|driver|encryption|family|ghost|online"
    r"|parental|password|removal|safe (?:connect|kids|search|web)|scanner|software updater"
    r"|speedup|true key|tuneup|utilities|vpn",
    re.I,
)
# An uninstalled antivirus may leave its line, so Security Center says which ones are there.
REGISTERED = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$p = @(Get-CimInstance -Namespace root/SecurityCenter2 AntiVirusProduct |
  Select-Object @{ n = 'Name'; e = { "$($_.displayName)" } })
@{ products = $p }"""
    + windows.TO_JSON
)
# They change Windows and its drivers by themselves, and promise a speed that they do not give.
OPTIMIZERS = re.compile(
    r"advanced systemcare|avast cleanup|avg tuneup|avira system speedup|boostspeed|driver booster"
    r"|driver easy|driverpack|driver updater|glary utilities|mycleanpc|norton utilities|outbyte"
    r"|pc accelerate|pc helpsoft|reimage|restoro|slimcleaner|system mechanic|tuneup utilities"
    r"|winoptimizer|wise care 365",
    re.I,
)
# What some makers leave in a new PC, and always has something running.
MAKER = re.compile(
    r"^(?:acer jumpstart|armou?ry crate|asus giftbox|dell digital delivery|dell supportassist"
    r"|hp client security|hp jumpstart|hp sure|hp wolf|lenovo welcome)\b",
    re.I,
)
TOP = 10
BEFORE = 3  # Days between the installation and the first failure.
QUIET = 7  # Days without failures before the first one. Without them, nobody knows when it began.
SHUTDOWNS = 2  # One alone may be a power cut.


def _days(text: object, today: date) -> int | None:
    """Days since a date written as 20261227. Many programs write none, or write it wrong."""
    try:
        return max(0, (today - datetime.strptime(str(text), "%Y%m%d").date()).days)
    except ValueError:
        return None


def programs(context: Context) -> list[tuple[str, int | None]]:
    """Name and days since each program was installed or updated. Windows is asked once."""
    if "programs" not in context.facts:
        found: dict[str, int | None] = {}
        for root, path in PLACES:
            for key in windows.keys(root, path):
                values = windows.values(root, rf"{path}\{key}")
                name = values.get("DisplayName")
                if not isinstance(name, str) or not name.strip() or values.get("SystemComponent"):
                    continue
                name, days = name.strip(), _days(values.get("InstallDate"), date.today())
                known = found.get(name)
                found[name] = min((d for d in (days, known) if d is not None), default=None)
        context.facts["programs"] = sorted(found.items(), key=lambda item: item[0].casefold())
    return context.facts["programs"]


def kind(name: str) -> str:
    """antivirus, optimizer, maker, or empty for all the others."""
    if OPTIMIZERS.search(name):
        return "optimizer"
    if ANTIVIRUS.search(name) and not NOT_ANTIVIRUS.search(name):
        return "antivirus"
    return "maker" if MAKER.search(name) else ""


def _maker(name: str) -> str:
    """The maker of an antivirus, written in one way: G Data and GData are the same."""
    found = ANTIVIRUS.search(name)
    return re.sub(r"\W", "", found[1]).casefold() if found else ""


def _registered(raw: dict) -> dict:
    return {"makers": {_maker(row["Name"].strip()) for row in windows.rows(raw, "products")}}


def registered(context: Context) -> set[str]:
    """Makers of the antivirus that Windows knows. The one of Windows is an empty name."""
    return windows.read(context, "registered", REGISTERED, _registered)["makers"]


def _antivirus(context: Context, makers: set[str]) -> int:
    """How many there are. Windows is only asked when the names say more than one."""
    if len(makers) < 2:
        return len(makers)
    try:
        return max(1, len(makers & registered(context)))
    except Skipped:  # Windows Server does not have Security Center.
        return len(makers)


def check_installed(context: Context) -> Check:
    found = [(name, group) for name, _ in programs(context) if (group := kind(name))]
    context.facts["installed"] = {"names": found}
    makers = {_maker(name) for name, group in found if group == "antivirus"}
    values = {
        "antivirus": _antivirus(context, makers),
        "optimizers": sum(group == "optimizer" for _, group in found),
        "maker": sum(group == "maker" for _, group in found),
    }
    status = "warning" if values["antivirus"] > 1 or values["optimizers"] else "ok"
    return Check("installed", "installed_found", status, values)


def _first_failures(context: Context) -> list[tuple[int, int]]:
    """Days since each kind of failure began, and days that its log reviewed."""
    found, asked = [], 0
    try:
        log = events.read(context)
        asked += 1
        kinds = [k for k, least in (("blue", 1), ("off", SHUTDOWNS)) if log[k] >= least]
        found += [(log["when"][k][0], log["days"]) for k in kinds if k in log["when"]]
    except Skipped:
        pass  # The other log may still answer.
    try:
        log = closings.read(context)
        asked += 1
        if log["first"] is not None:
            found.append((log["first"], log["days"]))
    except Skipped:
        pass
    if not asked:
        raise Skipped("windows_no_answer")
    return found


def check_recent(context: Context) -> Check:
    """A coincidence is not a proof, so it is never more than something to watch."""
    failures = _first_failures(context)
    if not failures:
        return Check("recent", "recent_no_failures", "ok")
    began = [first for first, days in failures if first + QUIET <= days]
    if not began:
        return Check("recent", "recent_unknown", "ok")
    found = [
        (name, days)
        for name, days in programs(context)
        if days is not None and any(first <= days <= first + BEFORE for first in began)
    ]
    context.facts["recent"] = {"names": found}
    if not found:
        return Check("recent", "recent_none", "ok")
    return Check("recent", "recent_found", "warning", {"n": len(found)})


def names(facts: dict) -> list[tuple[str, str]]:
    """(program, its group) that a scan already read, for the screen."""
    return windows.known(facts, "installed", "names")[:TOP]


def recent(facts: dict) -> list[tuple[str, int]]:
    """(program, days since it was installed) that a scan already read, for the screen."""
    return windows.known(facts, "recent", "names")[:TOP]


STEP = Step("installed", check_installed, seconds=0.2, limit=windows.LIMIT)
RECENT = Step(
    "recent",
    check_recent,
    seconds=0.5,
    limit=2 * windows.LIMIT,
    level="advanced",
    mode="full",
)
