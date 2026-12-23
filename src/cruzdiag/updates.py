"""Updates that Windows already knows are missing. Technician only, Advanced level.

It asks the Windows Update of this PC without connecting, so nothing is searched, downloaded or
installed. The answer is as recent as the last search that Windows did.
"""

from cruzdiag import windows
from cruzdiag.model import Check, Context, Step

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


STEP = Step("updates", check_updates, seconds=5, limit=65, cost="medium")
