"""Programs that failed or stopped answering, as Windows wrote them down. It only reads its log.

The check only gives how many failures there are. The names say what the person uses, so only
the technician edition shows them, on screen, and they never reach the report or the log.
"""

from cruzdiag import windows
from cruzdiag.model import MODES, Check, Context, Step

REPEATED = 3  # Failures of the same program. One alone can happen on any PC.
TOP = 5
# 1000 is a program that failed and 1002 one that stopped answering; both start with its name.
# The log has a fixed size, so on a busy PC it may reach back fewer days. Past the first 5000
# the answer would not change and Windows would take too long.
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$filter = '*[System[((Provider[@Name=''Application Error''] and EventID=1000) or
  (Provider[@Name=''Application Hang''] and EventID=1002)) and
  TimeCreated[timediff(@SystemTime) <= MILLISECONDS]]]'
$now = Get-Date
$first = (Get-WinEvent -LogName Application -Oldest -MaxEvents 1).TimeCreated
$e = @()
try { $e = Get-WinEvent -LogName Application -FilterXPath $filter -MaxEvents 5000 } catch {
  if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$p = $e | Group-Object { $_.Properties[0].Value } | ForEach-Object {
  @{ Name = $_.Name; Count = $_.Count
    First = [int][math]::Floor([math]::Max(0, ($now - $_.Group[-1].TimeCreated).TotalDays)) }
}
@{ days = ($now - $first).TotalDays; programs = @($p) }"""
    + windows.TO_JSON
)


def summarize(raw: dict, days: int = MODES["quick"]) -> dict:
    found, began = [], []
    for row in windows.rows(raw, "programs"):
        count, first = row["Count"], row["First"]
        if type(count) is not int or count < 1 or not isinstance(row["Name"], str):
            raise ValueError("Invalid event group")
        if type(first) is not int or first < 0:
            raise ValueError("Invalid date")
        if count >= REPEATED:
            began.append(first)
        found.append((row["Name"].strip(), count))
    return {
        "days": windows.reviewed(raw, days),
        "programs": sorted(found, key=lambda program: (-program[1], program[0].casefold())),
        "first": max(began, default=None),  # Days since the first failure that came back.
    }


def read(context: Context) -> dict:
    return windows.read(
        context,
        "closings",
        windows.period(QUERY, context.days),
        lambda raw: summarize(raw, context.days),
    )


def check_closings(context: Context) -> Check:
    found = read(context)
    counts, days = [count for _, count in found["programs"]], found["days"]
    if not counts:
        return Check("closings", "closings_none", "ok", {"days": days})
    status = "warning" if counts[0] >= REPEATED else "ok"
    values = {"n": sum(counts), "most": counts[0], "days": days}
    return Check("closings", "closings_found", status, values)


def programs(facts: dict) -> list[tuple[str, int]]:
    """(name, failures) that a scan already read, the most first. It does not ask Windows."""
    return windows.known(facts, "closings", "programs")[:TOP]


STEP = Step("closings", check_closings, seconds=1, limit=windows.LIMIT)
