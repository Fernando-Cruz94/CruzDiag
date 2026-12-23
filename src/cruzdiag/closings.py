"""Programs that failed or stopped answering, as Windows wrote them down. It only reads its log.

The check only gives how many failures there are. The names say what the person uses, so only
the technician edition shows them, on screen, and they never reach the report or the log.
"""

from cruzdiag import windows
from cruzdiag.model import Check, Context, Skipped, Step

DAYS = 7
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
$first = (Get-WinEvent -LogName Application -Oldest -MaxEvents 1).TimeCreated
$e = @()
try { $e = Get-WinEvent -LogName Application -FilterXPath $filter -MaxEvents 5000 } catch {
  if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$p = $e | Group-Object { $_.Properties[0].Value } -NoElement | Select-Object Name, Count
@{ days = ((Get-Date) - $first).TotalDays; programs = @($p) }""".replace(
        "MILLISECONDS", str(DAYS * 24 * 60 * 60 * 1000)
    )
    + windows.TO_JSON
)


def summarize(raw: dict) -> dict:
    found = []
    for row in windows.rows(raw, "programs"):
        count = row["Count"]
        if type(count) is not int or count < 1 or not isinstance(row["Name"], str):
            raise ValueError("Invalid event group")
        found.append((row["Name"].strip(), count))
    if type(raw["days"]) not in (int, float) or raw["days"] < 0:
        raise ValueError("Invalid event period")
    return {
        "days": max(1, min(DAYS, int(raw["days"]))),
        "programs": sorted(found, key=lambda program: (-program[1], program[0].casefold())),
    }


def check_closings(context: Context) -> Check:
    found = windows.read(context, "closings", QUERY, summarize)
    counts, days = [count for _, count in found["programs"]], found["days"]
    if not counts:
        return Check("closings", "closings_none", "ok", {"days": days})
    status = "warning" if counts[0] >= REPEATED else "ok"
    values = {"n": sum(counts), "most": counts[0], "days": days}
    return Check("closings", "closings_found", status, values)


def programs(facts: dict) -> list[tuple[str, int]]:
    """(name, failures) that a scan already read, the most first. It does not ask Windows."""
    found = facts.get("closings")
    return [] if found is None or isinstance(found, Skipped) else found["programs"][:TOP]


STEP = Step("closings", check_closings, seconds=1, limit=25)
