"""What Windows kept after its own serious failures. Only for the Full scan. It only reads.

There are two places: the failure reports of the Application log and the memory dumps of the
blue screens. A dump may have anything that was in memory, so it is never opened: only that it
exists and its date count.
"""

import time
from collections.abc import Iterator
from pathlib import Path

from cruzdiag import admin, windows
from cruzdiag.model import MODES, Check, Context, Skipped, Step

REPEATED = 2  # Different failures of the graphics. One alone can happen on any PC.
TOP = 5
DAY = 24 * 60 * 60
BLUE, LIVE = "BlueScreen", "LiveKernelEvent"
# These are of a program, and ``closings`` already counts them.
PROGRAMS = ("appcrash", "apphang", "moapp", "bex", "clr20", "crashpad")
# Codes that say which part failed, with the name that Microsoft gives them.
GRAPHICS = {
    "ea": "THREAD_STUCK_IN_DEVICE_DRIVER",
    "113": "VIDEO_DXGKRNL_FATAL_ERROR",
    "116": "VIDEO_TDR_FAILURE",
    "117": "VIDEO_TDR_TIMEOUT_DETECTED",
    "119": "VIDEO_SCHEDULER_INTERNAL_ERROR",
    "141": "VIDEO_ENGINE_TIMEOUT_DETECTED",
}
HARDWARE = {
    "101": "CLOCK_WATCHDOG_TIMEOUT",
    "124": "WHEA_UNCORRECTABLE_ERROR",
    "12b": "FAULTY_HARDWARE_CORRUPTED_PAGE",
}
# The others are only named, because they may have many causes.
NAMES = {
    **GRAPHICS,
    **HARDWARE,
    "a": "IRQL_NOT_LESS_OR_EQUAL",
    "1a": "MEMORY_MANAGEMENT",
    "1e": "KMODE_EXCEPTION_NOT_HANDLED",
    "24": "NTFS_FILE_SYSTEM",
    "3b": "SYSTEM_SERVICE_EXCEPTION",
    "50": "PAGE_FAULT_IN_NONPAGED_AREA",
    "7a": "KERNEL_DATA_INPAGE_ERROR",
    "7e": "SYSTEM_THREAD_EXCEPTION_NOT_HANDLED",
    "9f": "DRIVER_POWER_STATE_FAILURE",
    "d1": "DRIVER_IRQL_NOT_LESS_OR_EQUAL",
    "ef": "CRITICAL_PROCESS_DIED",
    "133": "DPC_WATCHDOG_VIOLATION",
    "139": "KERNEL_SECURITY_CHECK_FAILURE",
    "144": "BUGCODE_USB3_DRIVER",
    "154": "UNEXPECTED_STORE_EXCEPTION",
    "1c8": "MANUALLY_INITIATED_POWER_BUTTON_HOLD",
}
# Windows writes the same report again each time it tries to send it, so one failure can have
# hundreds of lines, for months. Property 19 is the number of the report, 2 its type and 5 the
# code. The real date is in the names of its files (15), and nothing else of them is kept.
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$filter = '*[System[Provider[@Name=''Windows Error Reporting''] and EventID=1001 and
  TimeCreated[timediff(@SystemTime) <= MILLISECONDS]]]'
$start = (Get-Date).AddDays(-PERIOD).ToString('yyyyMMdd')
$first = (Get-WinEvent -LogName Application -Oldest -MaxEvents 1).TimeCreated
$e = @()
try { $e = Get-WinEvent -LogName Application -FilterXPath $filter -MaxEvents 5000 } catch {
  if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$r = $e | Where-Object {
  $_.Properties.Count -gt 19 -and -not ("$($_.Properties[15].Value)" -match
    '-(20\d{6})-\d{4}[^\\]*\.dmp' -and $Matches[1] -lt $start)
} | ForEach-Object {
  $kernel = $_.Properties[2].Value -in 'BlueScreen', 'LiveKernelEvent'
  [pscustomobject]@{ Type = "$($_.Properties[2].Value)"; Number = "$($_.Properties[19].Value)"
    Code = $(if ($kernel) { "$($_.Properties[5].Value)" } else { '' }) }
} | Sort-Object Type, Code, Number -Unique | Group-Object Type, Code | ForEach-Object {
  @{ Type = $_.Group[0].Type; Code = $_.Group[0].Code; Count = $_.Count }
}
@{ days = ((Get-Date) - $first).TotalDays; reports = @($r) }"""
    + windows.TO_JSON
)


def summarize(raw: dict, days: int = MODES["full"]) -> dict:
    counts = dict.fromkeys(("blue", "hardware", "graphics", "other"), 0)
    others = []
    for row in windows.rows(raw, "reports"):
        kind, code, count = row["Type"], row["Code"], row["Count"]
        if not isinstance(kind, str) or not isinstance(code, str) or type(count) is not int:
            raise ValueError("Invalid report")
        if count < 1:
            raise ValueError("Invalid count of reports")
        if kind.casefold().startswith(PROGRAMS):
            continue
        code = code.casefold().removeprefix("0x").lstrip("0")
        known = kind in (BLUE, LIVE)
        part = "hardware" if code in HARDWARE else "graphics" if code in GRAPHICS else "other"
        counts["blue" if kind == BLUE else part if known else "other"] += count
        others.append((f"{kind} {code.upper()} {NAMES.get(code, '')}".strip(), count))
    return counts | {
        "days": windows.reviewed(raw, days),
        "reports": sorted(others, key=lambda report: (-report[1], report[0])),
    }


def check_reports(context: Context) -> Check:
    found = windows.read(
        context,
        "kernel",
        windows.period(QUERY, context.days).replace("PERIOD", str(context.days)),
        lambda raw: summarize(raw, context.days),
    )
    values = {name: found[name] for name in ("blue", "hardware", "graphics", "other", "days")}
    if found["blue"]:
        return Check("kernel_reports", "kernel_found", "critical", values)
    if found["hardware"] or found["graphics"] >= REPEATED:
        return Check("kernel_reports", "kernel_found", "warning", values)
    return Check("kernel_reports", "kernel_found", "ok", values)


def reports(facts: dict) -> list[tuple[str, int]]:
    """(type and code, how many) that a scan already read, the most first."""
    return windows.known(facts, "kernel", "reports")[:TOP]


def _dates(folder: Path) -> Iterator[float]:
    """When each dump was written."""
    try:
        yield from [file.stat().st_mtime for file in (folder / "Minidump").glob("*.dmp")]
    except FileNotFoundError:
        pass
    try:
        yield (folder / "MEMORY.DMP").stat().st_mtime
    except FileNotFoundError:
        pass


def check_dumps(context: Context) -> Check:
    try:
        # ``glob`` hides a folder that cannot be read, so it is listed first.
        folder = windows.SYSTEM.parent
        if (folder / "Minidump").is_dir():
            next((folder / "Minidump").iterdir(), None)
        dates = sorted(_dates(folder))
    except PermissionError as error:
        raise Skipped("windows_no_answer" if admin.is_admin() else "needs_admin") from error
    except OSError as error:
        raise Skipped("windows_no_answer") from error
    # The last failure leaves a small dump and a complete one, a moment apart.
    ages = [
        int(max(0, time.time() - date) // DAY)
        for n, date in enumerate(dates)
        if not n or date - dates[n - 1] > 600
    ]
    recent = [age for age in ages if age < context.days]
    if not recent:
        return Check("dumps", "dumps_none", "ok", {"days": context.days})
    values = {"n": len(recent), "last": min(recent), "days": context.days}
    return Check("dumps", "dumps_found", "critical", values)


STEPS = (
    Step(
        "kernel_reports",
        check_reports,
        seconds=1,
        limit=windows.LIMIT,
        level="advanced",
        mode="full",
    ),
    Step("dumps", check_dumps, seconds=0.1, limit=10, level="advanced", mode="full"),
)
