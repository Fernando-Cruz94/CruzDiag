"""Health that the internal disks report about themselves (SMART).

Advanced level: Windows only gives it to an administrator. It reads what the
disks already know. It starts no test and writes nothing.
"""

from cruzdiag import admin, windows
from cruzdiag.disk import NOT_INTERNAL
from cruzdiag.model import Check, Context, Skipped, Step

HEALTHY, DEGRADED, UNHEALTHY = 0, 1, 2  # Values of MSFT_PhysicalDisk (HealthStatus).
WORN = 90  # Percent of the life that the maker expects. At 100 it has been reached.
# Not every disk gives every figure, so one that is missing must not lose the others.
QUERY = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$d = Get-PhysicalDisk
$w = $p = @()
try { $w = $d | Get-StorageReliabilityCounter | Select-Object DeviceId, Wear } catch { }
try {
  $p = Get-CimInstance -Namespace root/wmi MSStorageDriver_FailurePredictStatus |
    Select-Object PredictFailure
} catch { }
$d = $d | Select-Object DeviceId, @{ n = 'Bus'; e = { $_.CimInstanceProperties['BusType'].Value } },
  @{ n = 'Health'; e = { $_.CimInstanceProperties['HealthStatus'].Value } }
@{ disks = @($d); wear = @($w); predicted = @($p) } | ConvertTo-Json -Depth 3 -Compress
"""


def summarize(raw: dict) -> dict:
    for key in ("disks", "wear", "predicted"):
        windows.rows(raw, key)
    if any(type(row["PredictFailure"]) is not bool for row in raw["predicted"]):
        raise ValueError("Invalid failure prediction")
    for row in raw["wear"]:
        wear = row["Wear"]
        if wear is not None and (type(wear) is not int or wear < 0):
            raise ValueError("Invalid wear")
    for row in raw["disks"]:
        if row["Health"] is not None and type(row["Health"]) is not int:
            raise ValueError("Invalid disk health")
    disks = {d["DeviceId"]: d["Health"] for d in raw["disks"] if d["Bus"] not in NOT_INTERNAL}
    health = list(disks.values())
    return {
        "total": len(disks),
        "known": sum(value in (HEALTHY, DEGRADED, UNHEALTHY) for value in health),
        "degraded": health.count(DEGRADED),
        # The two sources do not say which disk it is in the same way, so they are not added.
        "failing": max(health.count(UNHEALTHY), sum(p["PredictFailure"] for p in raw["predicted"])),
        "wear": max((w["Wear"] or 0 for w in raw["wear"] if w["DeviceId"] in disks), default=0),
    }


def check_disk_health(context: Context) -> Check:
    """One result for all the disks: the worst one."""
    if not admin.is_admin():
        raise Skipped("needs_admin")
    found = windows.read(context, "health", QUERY, summarize)
    if found["failing"]:
        return Check("disk_health", "disk_failing", "critical", {"n": found["failing"]})
    if found["degraded"]:
        return Check("disk_health", "disk_degraded", "warning", {"n": found["degraded"]})
    if found["wear"] >= WORN:
        return Check("disk_health", "disk_worn", "warning", {"n": found["wear"]})
    if not found["known"]:
        raise Skipped("health_unknown")
    return Check("disk_health", "disks_healthy", "ok", {"n": found["known"]})


STEP = Step("disk_health", check_disk_health, seconds=3, limit=windows.LIMIT, level="advanced")
