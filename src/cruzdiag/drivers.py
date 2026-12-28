"""Drivers without a signature or very old, and the graphics card. Only for the Full scan.

It only reads. CruzDiag never downloads or installs a driver. The names are only for the screen
of the technician and never reach the report or the log.
"""

from cruzdiag import windows
from cruzdiag.model import Check, Context, Step

OLD = 5 * 365  # Days. Many old drivers work well, so this is never a problem by itself.
TOP = 10
TURNED_OFF = 22  # The code of Windows for a device that someone turned off.
BASIC = "display.inf"  # The driver that Windows uses when the one of the card is missing.
# Of the old ones, only the kinds where a new driver usually matters. Some makers write a false
# date (Intel uses 1968), and the drivers of Windows itself always say 2006.
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$now = Get-Date
$kinds = 'DISPLAY', 'NET', 'MEDIA', 'SCSIADAPTER', 'HDC', 'BLUETOOTH', 'USB'
$all = @(Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.InfName })
$d = $all | Where-Object {
  $_.IsSigned -eq $false -or ($_.DeviceClass -in $kinds -and $_.DriverDate -and
    $_.DriverDate.Year -gt 2006 -and $_.DriverProviderName -ne 'Microsoft')
} | ForEach-Object {
  $days = $(if ($_.DriverDate) { [int][math]::Floor(($now - $_.DriverDate).TotalDays) })
  @{ Name = $_.DeviceName; Signed = $_.IsSigned -ne $false; Days = $days }
}
@{ total = $all.Count; drivers = @($d) }"""
    + windows.TO_JSON
)
GRAPHICS = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$now = Get-Date
$c = Get-CimInstance Win32_VideoController | ForEach-Object {
  $days = $(if ($_.DriverDate) { [int][math]::Floor(($now - $_.DriverDate).TotalDays) })
  @{ Name = $_.Name; Version = $_.DriverVersion; Inf = "$($_.InfFilename)"; Days = $days
    Code = [int]$_.ConfigManagerErrorCode }
}
@{ cards = @($c) }"""
    + windows.TO_JSON
)


def _text(value: object) -> str:
    if value is not None and not isinstance(value, str):
        raise ValueError("Invalid name")
    return (value or "").strip()


def _days(value: object) -> int | None:
    if value is not None and type(value) is not int:
        raise ValueError("Invalid date")
    return None if value is None else max(0, value)


def summarize(raw: dict) -> dict:
    unsigned, old = [], []
    for row in windows.rows(raw, "drivers"):
        name, days = _text(row["Name"]), _days(row["Days"])
        if type(row["Signed"]) is not bool:
            raise ValueError("Invalid signature")
        if not row["Signed"]:
            unsigned.append(name)
        elif days is not None and days >= OLD:
            old.append(name)
    if type(raw["total"]) is not int or raw["total"] < 1:
        raise ValueError("Invalid count of drivers")
    # Several parts of one device share its driver and its name.
    unsigned, old = (sorted(set(names), key=str.casefold) for names in (unsigned, old))
    named = [*((n, "unsigned") for n in unsigned), *((n, "old") for n in old)]
    return {"total": raw["total"], "unsigned": len(unsigned), "old": len(old), "names": named}


def check_drivers(context: Context) -> Check:
    found = windows.read(context, "drivers", QUERY, summarize)
    values = {name: found[name] for name in ("total", "unsigned", "old")}
    return Check("drivers", "drivers_found", "warning" if found["unsigned"] else "ok", values)


def names(facts: dict) -> list[tuple[str, str]]:
    """(device, "unsigned" or "old") that a scan already read, for the screen."""
    return windows.known(facts, "drivers", "names")[:TOP]


def summarize_graphics(raw: dict) -> dict:
    cards, ages = [], []
    wrong = basic = 0
    for row in windows.rows(raw, "cards"):
        code, days = row["Code"], _days(row["Days"])
        if type(code) is not int or code < 0:
            raise ValueError("Invalid device code")
        plain = _text(row["Inf"]).casefold() == BASIC
        basic += plain
        wrong += code not in (0, TURNED_OFF)
        if days is not None and not plain:
            ages.append(days)
        cards.append((_text(row["Name"]), _text(row["Version"])))
    return {"n": len(cards), "wrong": wrong, "basic": basic, "ages": ages, "cards": cards}


def check_graphics(context: Context) -> Check:
    found = windows.read(context, "graphics", GRAPHICS, summarize_graphics)
    if not found["n"]:
        return Check("graphics", "graphics_none", "ok")
    if found["wrong"]:
        return Check("graphics", "graphics_wrong", "warning", {"n": found["wrong"]})
    if found["basic"]:
        return Check("graphics", "graphics_basic", "warning", {"n": found["basic"]})
    if not found["ages"]:
        return Check("graphics", "graphics_no_date", "ok", {"n": found["n"]})
    values = {"n": found["n"], "months": max(found["ages"]) // 30}
    return Check("graphics", "graphics_fine", "ok", values)


def cards(facts: dict) -> list[tuple[str, str]]:
    """(name, version of its driver) that a scan already read, for the screen."""
    return windows.known(facts, "graphics", "cards")


STEPS = (
    Step("drivers", check_drivers, 3, windows.LIMIT, cost="medium", level="advanced", mode="full"),
    Step("graphics", check_graphics, seconds=0.7, limit=windows.LIMIT, mode="full"),
)
