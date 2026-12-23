"""Device sheet: what this PC is like at this moment. It only reads.

Technician only: the client edition does not include this module. Unlike a ``Check``, a
``Fact`` can hold names (models, and personal data if asked), so it never goes to the log.
"""

import ctypes
import time
import winreg
from collections.abc import Callable, Sequence
from ctypes import wintypes
from dataclasses import dataclass, field, replace
from datetime import datetime

import psutil

from cruzdiag import (
    devices,
    disk,
    events,
    firmware,
    health,
    identity,
    performance,
    scan,
    security,
    startup,
    updates,
    windows,
)
from cruzdiag.crash import Problem, log
from cruzdiag.identity import clean
from cruzdiag.model import Check, Context, Limits, Skipped
from cruzdiag.network import CABLE, CONNECTED, ENABLED, WIFI

QUERY = (
    """
$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
$s = Get-CimInstance Win32_OperatingSystem | Select-Object Caption, BuildNumber, OSArchitecture
$c = Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer, Model, SystemFamily
$b = Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer, Product
$p = Get-CimInstance Win32_Processor |
  Select-Object Name, NumberOfCores, NumberOfLogicalProcessors
$n = @{ Namespace = 'root/StandardCimv2' }
$a = Get-CimInstance @n MSFT_NetAdapter | Where-Object { $_.ConnectorPresent } |
  Select-Object InterfaceDescription, InterfaceType, MediaConnectState, InterfaceAdminStatus
@{ system = @($s); computer = @($c); board = @($b); processors = @($p); adapters = @($a)
  complete = $Error.Count -eq 0 }"""
    + windows.TO_JSON
)
# Asked only when the technician wants to see the personal data.
PERSONAL_QUERY = (
    """
$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
$b = Get-CimInstance Win32_BIOS | Select-Object SerialNumber
$n = Get-CimInstance Win32_NetworkAdapterConfiguration -Filter 'IPEnabled=TRUE' |
  Select-Object IPAddress, MACAddress, DefaultIPGateway
@{ bios = @($b); networks = @($n); complete = $Error.Count -eq 0 }"""
    + windows.TO_JSON
)
PERSONAL = ("device.ip", "device.mac", "device.serial")
LIMIT = 25  # Seconds for each part. Windows has 20 to answer a question.
# Only in the Advanced level, below the rest. They are the same checks of a scan.
ADVANCED = (
    ("device.security", (health.STEP, *security.STEPS, *firmware.STEPS)),
    ("device.windows", (events.STEP, devices.STEP, startup.STEP, updates.STEP)),
)


@dataclass(frozen=True)
class Fact:
    """One line of the sheet. ``name`` and ``data`` are catalog keys; ``values`` fills data."""

    name: str
    data: str
    values: dict[str, int | str] = field(default_factory=dict)
    status: str = ""  # Only for what can be high, and for what could not be read.


@dataclass
class Sheet:
    taken_at: datetime
    facts: list[Fact] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)  # Errors of CruzDiag itself.


def read(
    personal: bool = False,
    record: Callable[[Exception, str], Problem] | None = None,
    doing: Callable[[str], None] = lambda name: None,
    limits: Limits | None = None,
    parts: Sequence[tuple[str, Callable[[Context], list[Fact]]]] | None = None,
) -> Sheet:
    """Read the whole sheet, or only some ``parts``.

    A part that fails says why and never stops the others.
    """
    context, sheet = Context(limits), Sheet(datetime.now())
    chosen = (*(PARTS if parts is None else parts), *(PERSONAL_PARTS if personal else ()))
    for name, run in chosen:
        doing(name)
        started = time.monotonic()
        try:
            facts = scan.attempt(run, context, LIMIT)
            sheet.facts += facts
            status = ",".join(sorted({fact.status or "ok" for fact in facts}))
        except Skipped as skipped:
            status = "skipped"
            sheet.facts.append(Fact(name, f"data.{skipped.reason}", status="skipped"))
        except Exception as error:  # One broken part must not hide the rest.
            status = "check_failed"
            sheet.facts.append(Fact(name, "data.check_failed", status="skipped"))
            if record:
                sheet.problems.append(record(error, name.split(".")[1]))
        log.info("device %s: %s in %.3f s", name, status, time.monotonic() - started)
    if not personal:
        sheet.facts += [Fact(name, "device.hidden") for name in PERSONAL]
    return sheet


def start_advanced(
    record: Callable[[Exception, str], Problem] | None = None, limits: Limits | None = None
) -> scan.ScanSession:
    """Read the advanced part. It takes longer, so it goes on while the rest is on screen."""
    steps = [step for _, group in ADVANCED for step in group]
    return scan.ScanSession("device", steps, record, limits)


def advanced(session: scan.ScanSession) -> list[tuple[str, list[Fact]]]:
    """What is known so far: the title of each group and its facts."""
    checks = {check.name: _from_check(check) for check in list(session.result.checks)}
    found = []
    for title, steps in ADVANCED:
        facts = [checks[step.name] for step in steps if step.name in checks]
        if title == "device.security":  # A check cannot hold the version, which is text.
            for maker, version in firmware.bios(session.facts):
                name = f"{maker} {version}".strip()
                facts.append(Fact("tech.bios", "device.is", {"name": name}))
        if facts:
            found.append((title, facts))
    return found


def _ask(context: Context, part: str) -> list[dict]:
    keys = ("system", "computer", "board", "processors", "adapters", "complete")
    raw = windows.read(context, "device", QUERY, lambda raw: {k: raw[k] for k in keys})
    return _rows(raw, part)


def _rows(raw: dict, part: str) -> list[dict]:
    """Nothing because of an error is not the same as nothing in this PC."""
    try:
        rows = windows.rows(raw, part)
    except (KeyError, TypeError) as error:
        raise Skipped("windows_no_answer") from error
    if type(raw["complete"]) is not bool or (not rows and not raw["complete"]):
        raise Skipped("windows_no_answer")
    return rows


def _first(rows: list[dict]) -> dict:
    if not rows:
        raise Skipped("windows_no_answer")
    return rows[0]


def _from_check(check: Check) -> Fact:
    return Fact(f"check.{check.name}", f"data.{check.data}", check.values, check.status)


def system(context: Context) -> list[Fact]:
    found = _first(_ask(context, "system"))
    path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    more = windows.values(winreg.HKEY_LOCAL_MACHINE, path)
    name, version = clean(found["Caption"]), more.get("DisplayVersion", "")
    build = ".".join(str(part) for part in (found["BuildNumber"], more.get("UBR")) if part)
    values = {"name": f"{name} {version}".strip(), "build": build, "bits": found["OSArchitecture"]}
    return [Fact("device.system", "device.system_data", values)]


def computer(context: Context) -> list[Fact]:
    """The model, or the motherboard in a PC built from parts."""
    found = _first(_ask(context, "computer"))
    name = identity.model_name(found["Manufacturer"], found["Model"], found["SystemFamily"])
    if name:
        return [Fact("device.computer", "device.is", {"name": name})]
    board = (_ask(context, "board") or [{"Manufacturer": "", "Product": ""}])[0]
    if name := identity.model_name(board["Manufacturer"], board["Product"]):
        return [Fact("device.computer", "device.board", {"name": name})]
    return [Fact("device.computer", "device.no_model")]


def processor(context: Context) -> list[Fact]:
    found = _ask(context, "processors")
    values = {
        "name": clean(_first(found)["Name"]),
        "cores": sum(item["NumberOfCores"] or 0 for item in found),
        "threads": sum(item["NumberOfLogicalProcessors"] or 0 for item in found),
    }
    return [Fact("check.processor", "device.processor_data", values)]


def memory(context: Context) -> list[Fact]:
    return [_from_check(performance.check_memory(context))]


def windows_disk(context: Context) -> list[Fact]:
    return [_from_check(disk.check_windows_disk(context))]


def disk_type(context: Context) -> list[Fact]:
    return [replace(_from_check(disk.check_disk_type(context)), status="")]


def other_disks(context: Context) -> list[Fact]:
    drives = disk.read_disks(context)["others"]
    return [
        Fact("device.other_disk", "data.drive_free", drive.values, drive.status(context.limits))
        for drive in drives
    ] or [Fact("device.other_disk", "data.no_other_disks")]


def restart(context: Context) -> list[Fact]:
    start = psutil.boot_time()
    hours = max(0, int(time.time() - start)) // 3600
    values = {
        "date": _date(datetime.fromtimestamp(start)),
        "days": hours // 24,
        "hours": hours % 24,
    }
    return [Fact("device.restart", "device.restart_data", values)]


def networks(context: Context) -> list[Fact]:
    facts = []
    for adapter in _ask(context, "adapters"):
        kind = {WIFI: "wifi", CABLE: "cable"}.get(adapter["InterfaceType"], "network")
        if adapter["InterfaceAdminStatus"] != ENABLED:
            state = "disabled"
        else:
            connected = adapter["MediaConnectState"] == CONNECTED
            state = "connected" if connected else "disconnected"
        name = clean(adapter["InterfaceDescription"])
        facts.append(Fact(f"device.{kind}", f"device.{state}", {"name": name}))
    # The connected ones first.
    facts.sort(key=lambda fact: fact.data != "device.connected")
    return facts or [Fact("device.network", "data.no_adapter")]


def battery(context: Context) -> list[Fact]:
    found = psutil.sensors_battery()
    if found is None:
        return [Fact("device.battery", "device.not_present")]
    data = "device.plugged" if found.power_plugged else "device.on_battery"
    return [Fact("device.battery", data, {"n": int(found.percent)})]


class _Display(ctypes.Structure):
    """DISPLAY_DEVICEW."""

    _fields_ = [
        ("size", wintypes.DWORD),
        ("name", wintypes.WCHAR * 32),
        ("text", wintypes.WCHAR * 128),
        ("flags", wintypes.DWORD),
        ("id", wintypes.WCHAR * 128),
        ("key", wintypes.WCHAR * 128),
    ]


class _Mode(ctypes.Structure):
    """DEVMODEW. Only the size and the resolution have a name."""

    _fields_ = [
        ("before", ctypes.c_byte * 68),
        ("size", wintypes.WORD),
        ("middle", ctypes.c_byte * 102),
        ("width", wintypes.DWORD),
        ("height", wintypes.DWORD),
        ("after", ctypes.c_byte * 40),
    ]


def resolutions() -> list[tuple[int, int]]:
    """Real width and height of each screen in use, the main one first."""
    in_use, main, current = 1, 4, wintypes.DWORD(-1)
    user32, found, number = ctypes.windll.user32, [], 0
    display = _Display(size=ctypes.sizeof(_Display))
    while user32.EnumDisplayDevicesW(None, number, ctypes.byref(display), 0):
        number += 1
        mode = _Mode(size=ctypes.sizeof(_Mode))
        if display.flags & in_use and user32.EnumDisplaySettingsW(
            display.name, current, ctypes.byref(mode)
        ):
            found.append((not display.flags & main, mode.width, mode.height))
    return [(width, height) for _, width, height in sorted(found, key=lambda item: item[0])]


def screens(context: Context) -> list[Fact]:
    return [
        Fact("device.screen", "device.screen_data", {"width": width, "height": height})
        for width, height in resolutions()
    ] or [Fact("device.screen", "device.not_present")]


def clock(context: Context) -> list[Fact]:
    path = r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation"
    zone = windows.values(winreg.HKEY_LOCAL_MACHINE, path).get("TimeZoneKeyName", "")
    now = datetime.now().astimezone()
    # Windows leaves old letters after the end of this name.
    text = ", ".join(part for part in (f"UTC{now:%:z}", zone.split("\0")[0]) if part)
    return [Fact("device.time", "device.time_data", {"date": _date(now), "zone": text})]


def _date(moment: datetime) -> str:
    return f"{moment:%Y-%m-%d %H:%M}"


def _ask_personal(context: Context, part: str) -> list[dict]:
    keys = ("bios", "networks", "complete")
    raw = windows.read(context, "personal", PERSONAL_QUERY, lambda raw: {k: raw[k] for k in keys})
    rows = _rows(raw, part)
    if part == "bios":
        return rows
    # Virtual adapters also have addresses; the ones with a way out are the ones in use.
    return [n for n in rows if n["DefaultIPGateway"]] or rows


def _shown(name: str, texts: list[str]) -> list[Fact]:
    found = ", ".join(dict.fromkeys(text for text in texts if text))
    return [Fact(name, "device.is", {"name": found}) if found else Fact(name, "device.not_present")]


def pc_name(context: Context) -> list[Fact]:
    return _shown("device.pc_name", [identity.pc_name()])


def user(context: Context) -> list[Fact]:
    return _shown("device.user", [identity.user_name()])


def ip(context: Context) -> list[Fact]:
    found = [a for n in _ask_personal(context, "networks") for a in n["IPAddress"] or []]
    return _shown("device.ip", [address for address in found if "." in address] or found)


def mac(context: Context) -> list[Fact]:
    return _shown("device.mac", [n["MACAddress"] for n in _ask_personal(context, "networks")])


def serial(context: Context) -> list[Fact]:
    return _shown(
        "device.serial", [clean(b["SerialNumber"]) for b in _ask_personal(context, "bios")]
    )


PARTS = (
    ("device.pc_name", pc_name),
    ("device.user", user),
    ("device.system", system),
    ("device.computer", computer),
    ("check.processor", processor),
    ("check.memory", memory),
    ("check.windows_disk", windows_disk),
    ("check.disk_type", disk_type),
    ("device.other_disk", other_disks),
    ("device.restart", restart),
    ("device.network", networks),
    ("device.battery", battery),
    ("device.screen", screens),
    ("device.time", clock),
)
PERSONAL_PARTS = tuple(zip(PERSONAL, (ip, mac, serial), strict=True))
