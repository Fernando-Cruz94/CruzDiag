"""Important errors that Windows wrote in its System log. Technician only, Advanced level.

A healthy PC has many errors that mean nothing, so a short catalog says which ones matter. The
others are counted as unclassified and never hidden. The text of an event is not read, because
it may have names or paths: only its source, its number and how many there are.
"""

from cruzdiag import windows
from cruzdiag.model import Check, Context, Step

DAYS = 7
TOP = 5
POWER = "microsoft-windows-kernel-power"
# The same number means other things in another source, so both are needed.
CATALOG = {
    ("disk", 7): "disk",  # Bad block.
    ("disk", 52): "disk",  # The disk expects to fail.
    ("ntfs", 55): "disk",  # The file system is damaged.
    ("microsoft-windows-ntfs", 55): "disk",
    ("microsoft-windows-wer-systemerrorreporting", 1001): "blue",
    ("bugcheck", 1001): "blue",
    (POWER, 41): "power",
    ("eventlog", 6008): "closed",  # Windows writes it for the same shutdown as the one above.
    ("disk", 11): "slow",  # Error of the controller, often a cable or an external disk.
    ("disk", 51): "slow",
    ("disk", 153): "slow",  # Windows had to repeat a read or a write.
}
HARDWARE = "microsoft-windows-whea-logger"  # All its errors come from the hardware itself.
RESET = 129  # The disk stopped answering. Each kind of disk has its own source.
RESET_SOURCES = ("storahci", "stornvme", "iastor", "nvme", "amdsata", "rcraid", "vhdmp")
# Kinds of problem, the most serious first, with their status.
KINDS = {
    "disk": "critical",
    "hardware": "critical",
    "blue": "critical",
    "slow": "warning",
    "off": "warning",
}
# Levels: 1 critical, 2 error, 3 warning. Of the warnings, only the ones about disks are read.
# A blue screen leaves its code in event 41, also when Windows could not save anything else.
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$filter = '*[System[(Level=1 or Level=2 or
  (Level=3 and (EventID=51 or EventID=52 or EventID=129 or EventID=153))) and
  TimeCreated[timediff(@SystemTime) <= MILLISECONDS]]]'
$first = (Get-WinEvent -LogName System -Oldest -MaxEvents 1).TimeCreated
$e = @()
try { $e = Get-WinEvent -LogName System -FilterXPath $filter -MaxEvents 5000 } catch {
  if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$g = $e | Group-Object ProviderName, Id, Level | ForEach-Object {
  $one = $_.Group[0]
  @{ Source = $one.ProviderName; Id = $one.Id; Level = [int]$one.Level; Count = $_.Count }
}
$b = @($e | Where-Object {
  $_.Id -eq 41 -and $_.ProviderName -eq 'Microsoft-Windows-Kernel-Power' -and
  $_.Properties.Count -and $_.Properties[0].Value -ne 0
}).Count
@{ days = ((Get-Date) - $first).TotalDays; blue = $b; groups = @($g) }""".replace(
        "MILLISECONDS", str(DAYS * 24 * 60 * 60 * 1000)
    )
    + windows.TO_JSON
)


def _kind(source: str, number: int, level: int) -> str | None:
    """Kind of an event, ``other`` for an error that is not in the catalog, or None."""
    source = source.casefold()
    if source == HARDWARE and level < 3:
        return "hardware"
    if number == RESET and source.startswith(RESET_SOURCES):
        return "slow"
    return CATALOG.get((source, number)) or ("other" if level < 3 else None)


def summarize(raw: dict) -> dict:
    counts = dict.fromkeys(("disk", "hardware", "blue", "power", "closed", "slow", "other"), 0)
    others: dict[str, int] = {}
    for row in windows.rows(raw, "groups"):
        source, numbers = row["Source"], [row[key] for key in ("Id", "Level", "Count")]
        if not isinstance(source, str) or any(type(n) is not int or n < 0 for n in numbers):
            raise ValueError("Invalid event group")
        number, level, count = numbers
        kind = _kind(source, number, level)
        if kind:
            counts[kind] += count
        if kind == "other":
            name = f"{source} ({number})"
            others[name] = others.get(name, 0) + count
    if type(raw["blue"]) is not int or raw["blue"] < 0:
        raise ValueError("Invalid count of blue screens")
    if type(raw["days"]) not in (int, float) or raw["days"] < 0:
        raise ValueError("Invalid event period")
    # Windows writes the same shutdown up to three times, so they are not added.
    blue = max(counts["blue"], raw["blue"])
    shutdowns = max(counts["power"], counts["closed"])
    return {
        "disk": counts["disk"],
        "hardware": counts["hardware"],
        "blue": blue,
        "slow": counts["slow"],
        "off": max(0, shutdowns - blue),
        "other": counts["other"],
        "days": max(1, min(DAYS, int(raw["days"]))),
        "others": sorted(others.items(), key=lambda event: (-event[1], event[0].casefold())),
    }


def check_events(context: Context) -> Check:
    found = windows.read(context, "events", QUERY, summarize)
    values = {name: found[name] for name in (*KINDS, "other", "days")}
    for kind, status in KINDS.items():
        if found[kind]:
            return Check("events", "events_found", status, values)
    rest = {name: values[name] for name in ("other", "days")}
    return Check("events", "events_none", "ok", rest)


def unclassified(facts: dict) -> list[tuple[str, int]]:
    """(source and number, how many) that a scan already read, the most first."""
    return windows.known(facts, "events", "others")[:TOP]


STEP = Step("events", check_events, seconds=1.5, limit=25)
