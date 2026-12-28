"""Updates that Windows already knows are missing. Advanced level.

It asks the Windows Update of this PC without connecting, so nothing is searched, downloaded or
installed. The answer is as recent as the last search that Windows did. The Full scan also looks
at which updates failed again and again. Their names may say which programs the person has, so
they are only for the screen of the technician.
"""

from cruzdiag import windows
from cruzdiag.model import MODES, Check, Context, Step

OLD = 30  # Days without a search. Windows does one almost every day.
NEVER = 3650
SOFTWARE, DRIVER = 1, 2
# The antivirus gets its definitions many times a day by itself, so they are not counted.
DEFINITIONS = "e0789628-ce08-4437-be74-2495b842f43b"
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$s = (New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher()
$s.Online = $false
$r = $s.Search('IsInstalled=0 and IsHidden=0')
if ($r.ResultCode -ne 2) { throw 'The search did not end' }
$u = @($r.Updates) | Where-Object {
  @($_.Categories | ForEach-Object { $_.CategoryID }) -notcontains 'DEFINITIONS'
} | ForEach-Object { @{ Type = [int]$_.Type; Optional = [bool]$_.BrowseOnly } }
$days = $null
try {
  $last = (New-Object -ComObject Microsoft.Update.AutoUpdate).Results.LastSearchSuccessDate
  if ($last) { $days = [int][math]::Floor(((Get-Date).ToUniversalTime() - $last).TotalDays) }
} catch { }
@{ updates = @($u); days = $days }""".replace("DEFINITIONS", DEFINITIONS)
    + windows.TO_JSON
)

REPEATED = 2  # Failures of the same update that was not installed later.
TOP = 5
# 19 is an update that was installed and 20 one that failed; the place of its number changes.
FAILED = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$filter = '*[System[Provider[@Name=''Microsoft-Windows-WindowsUpdateClient''] and
  (EventID=19 or EventID=20) and TimeCreated[timediff(@SystemTime) <= MILLISECONDS]]]'
$first = (Get-WinEvent -LogName System -Oldest -MaxEvents 1).TimeCreated
$e = @()
try { $e = Get-WinEvent -LogName System -FilterXPath $filter -MaxEvents 5000 } catch {
  if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$done = @{}
$e | Where-Object { $_.Id -eq 19 } | ForEach-Object {
  $id = "$($_.Properties[1].Value)"
  if (-not $done[$id] -or $done[$id] -lt $_.TimeCreated) { $done[$id] = $_.TimeCreated }
}
$f = $e | Where-Object { $_.Id -eq 20 } | Group-Object { "$($_.Properties[2].Value)" } |
  ForEach-Object {
    $last = $_.Group[0]
    @{ Name = "$($last.Properties[1].Value)"; Count = $_.Count
      Fixed = [bool]($done[$_.Name] -and $done[$_.Name] -gt $last.TimeCreated) }
  }
@{ days = ((Get-Date) - $first).TotalDays; failed = @($f) }"""
    + windows.TO_JSON
)


def summarize(raw: dict) -> dict:
    rows = windows.rows(raw, "updates")
    if any(r["Type"] not in (SOFTWARE, DRIVER) or type(r["Optional"]) is not bool for r in rows):
        raise ValueError("Invalid update")
    days = raw["days"]
    if days is not None and type(days) is not int:
        raise ValueError("Invalid date of the last search")
    drivers = sum(row["Type"] == DRIVER for row in rows)
    optional = sum(row["Type"] == SOFTWARE and row["Optional"] for row in rows)
    return {
        "n": len(rows) - drivers - optional,
        "drivers": drivers,
        "optional": optional,
        # A date of tomorrow is a clock that changed, and one of 1899 means that there is none.
        "days": None if days is None or days > NEVER else max(0, days),
    }


def check_updates(context: Context) -> Check:
    values = dict(windows.read(context, "updates", QUERY, summarize, timeout=60))
    days = values["days"]
    if days is None:
        del values["days"]
        return Check("updates", "updates_no_date", "warning" if values["n"] else "ok", values)
    status = "warning" if values["n"] or days > OLD else "ok"
    return Check("updates", "updates_known", status, values)


STEP = Step("updates", check_updates, seconds=5, limit=65, cost="medium", level="advanced")


def summarize_failures(raw: dict, days: int = MODES["full"]) -> dict:
    fixed, pending = 0, []
    for row in windows.rows(raw, "failed"):
        name, count = row["Name"], row["Count"]
        if not isinstance(name, str) or type(count) is not int or count < 1:
            raise ValueError("Invalid update")
        if type(row["Fixed"]) is not bool:
            raise ValueError("Invalid state of an update")
        if row["Fixed"]:
            fixed += 1
        else:
            pending.append((name.strip(), count))
    return {
        "fixed": fixed,
        "failed": sorted(pending, key=lambda update: (-update[1], update[0].casefold())),
        "days": windows.reviewed(raw, days),
    }


def check_failures(context: Context) -> Check:
    found = windows.read(
        context,
        "update_failures",
        windows.period(FAILED, context.days),
        lambda raw: summarize_failures(raw, context.days),
    )
    counts = [count for _, count in found["failed"]]
    if not counts:
        values = {"fixed": found["fixed"], "days": found["days"]}
        return Check("update_failures", "failures_none", "ok", values)
    status = "warning" if counts[0] >= REPEATED else "ok"
    values = {"n": len(counts), "most": counts[0], "fixed": found["fixed"], "days": found["days"]}
    return Check("update_failures", "failures_found", status, values)


def failures(facts: dict) -> list[tuple[str, int]]:
    """(name, times) of the updates that a scan already read, the most first."""
    return windows.known(facts, "update_failures", "failed")[:TOP]


FAILURES = Step(
    "update_failures", check_failures, seconds=1, limit=windows.LIMIT, level="advanced", mode="full"
)
