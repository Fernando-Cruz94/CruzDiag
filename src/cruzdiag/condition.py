"""How this PC is holding up: battery, power plan, reserved memory and stability.

Only for the Full scan. It only reads.
"""

import ctypes
import winreg
from ctypes import wintypes

from cruzdiag import windows
from cruzdiag.model import Check, Context, Skipped, Step
from cruzdiag.performance import level

WORN = 60  # Percent of its first capacity. Below it, a battery lasts clearly less.
UNSTABLE = 50  # Tenths. Windows gives from 1 to 10 points.
PLANS = {
    "381b4222-f694-41f0-9685-ff5bb260df2e": "plan_balanced",
    "a1841308-3541-4fab-bc81-f71556f20b4a": "plan_saver",
    "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": "plan_high",
    "e9a42b02-d5df-448d-aa00-03f14749eb61": "plan_high",
}
PLAN_KEY = r"SYSTEM\CurrentControlSet\Control\Power\User\PowerSchemes"
BATTERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$b = @(Get-CimInstance Win32_Battery).Count
$full = $design = @()
if ($b) {
  $full = @(Get-CimInstance -Namespace root/wmi BatteryFullChargedCapacity |
    ForEach-Object { [long]$_.FullChargedCapacity })
  $design = @(Get-CimInstance -Namespace root/wmi BatteryStaticData |
    ForEach-Object { [long]$_.DesignedCapacity })
}
@{ batteries = $b; full = @($full); design = @($design) }"""
    + windows.TO_JSON
)
STABILITY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$start = (Get-Date).AddDays(-PERIOD)
$m = @(Get-CimInstance Win32_ReliabilityStabilityMetrics |
  Where-Object { $_.TimeGenerated -ge $start } | Sort-Object TimeGenerated)
$p = @($m | ForEach-Object { [int][math]::Floor(10 * $_.SystemStabilityIndex) })
$days = $(if ($m) { ((Get-Date) - $m[0].TimeGenerated).TotalDays } else { 0 })
@{ days = $days; points = @($p) }"""
    + windows.TO_JSON
)


def summarize_battery(raw: dict) -> dict:
    if type(raw["batteries"]) is not int or raw["batteries"] < 0:
        raise ValueError("Invalid count of batteries")
    if not raw["batteries"]:
        return {"health": None}
    full, design = raw["full"], raw["design"]
    if any(type(n) is not int or n < 0 for n in (*full, *design)):
        raise ValueError("Invalid capacity")
    if len(full) != len(design) or not sum(design) or not sum(full):
        raise ValueError("The battery does not say its capacity")
    # A new battery can hold a bit more than it promises.
    return {"health": min(100, 100 * sum(full) // sum(design))}


def check_battery(context: Context) -> Check:
    health = windows.read(context, "battery", BATTERY, summarize_battery)["health"]
    if health is None:
        return Check("battery", "battery_none", "ok")
    status = "warning" if health < WORN else "ok"
    return Check("battery", "battery_health", status, {"n": health})


def check_plan(context: Context) -> Check:
    active = windows.values(winreg.HKEY_LOCAL_MACHINE, PLAN_KEY).get("ActivePowerScheme")
    if not isinstance(active, str):
        raise Skipped("windows_no_answer")
    data = PLANS.get(active.casefold(), "plan_other")
    return Check("power_plan", data, "warning" if data == "plan_saver" else "ok")


class _Performance(ctypes.Structure):
    """PERFORMANCE_INFORMATION of Windows. The sizes are in pages."""

    _fields_ = [
        ("size", wintypes.DWORD),
        *((name, ctypes.c_size_t) for name in ("committed", "limit", "peak", "total", "free")),
        *((name, ctypes.c_size_t) for name in ("cache", "kernel", "paged", "nonpaged", "page")),
        *((name, wintypes.DWORD) for name in ("handles", "processes", "threads")),
    ]


def read_committed() -> tuple[int, int]:
    """Bytes that the programs have reserved, and how many they can reserve."""
    found = _Performance()
    found.size = ctypes.sizeof(found)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(found), found.size):
        raise Skipped("windows_no_answer")
    return found.committed * found.page, found.limit * found.page


def check_committed(context: Context) -> Check:
    used, limit = read_committed()
    if limit <= 0 or not 0 <= used:
        raise Skipped("windows_no_answer")
    percent = min(100, 100 * used / limit)
    # Windows can make its page file bigger, so this is never critical.
    status = "ok" if level(percent, context.limits.memory) == "ok" else "warning"
    values = {"n": int(percent), "used": used // 1024**3, "size": round(limit / 1024**3)}
    return Check("committed", "committed_use", status, values)


def summarize_stability(raw: dict, days: int) -> dict:
    points = raw["points"]
    if not points or any(type(n) is not int or not 0 <= n <= 100 for n in points):
        raise ValueError("Invalid stability")
    return {"now": points[-1], "low": min(points), "days": windows.reviewed(raw, days)}


def check_stability(context: Context) -> Check:
    found = windows.read(
        context,
        "stability",
        STABILITY.replace("PERIOD", str(context.days)),
        lambda raw: summarize_stability(raw, context.days),
    )
    now, low = found["now"], found["low"]
    values = {"n": now // 10, "tenth": now % 10, "low": low // 10, "low_tenth": low % 10}
    status = "warning" if now < UNSTABLE else "ok"
    return Check("stability", "stability_points", status, values | {"days": found["days"]})


STEPS = (
    Step("stability", check_stability, seconds=1, limit=windows.LIMIT, mode="full"),
    Step("committed", check_committed, seconds=0.1, limit=10, mode="full"),
    Step("power_plan", check_plan, seconds=0.1, limit=10, mode="full"),
    Step("battery", check_battery, seconds=1, limit=windows.LIMIT, mode="full"),
)
