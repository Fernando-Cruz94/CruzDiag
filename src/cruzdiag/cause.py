"""The problem to fix first. Technician only: the client edition does not include this module.

Each layer of the network needs the one before, so the first that fails is the root cause and
the rest are its consequences. The checks of the PC are independent, so each one is its own
problem. The full diagnosis has both.

It only reads the results of a scan. The commands are shown to be copied and never run.
"""

from dataclasses import dataclass, field, replace

from cruzdiag import events, kernel, tuning
from cruzdiag.model import Check
from cruzdiag.network import STEPS
from cruzdiag.scan import ScanResult

Dates = dict[str, tuple[int, int]]  # Days since the first and the last event of each kind.
LAYERS = {step.name for step in STEPS}
# These give a count, so the check and its status say which cause it is.
COUNTED = ("replies", "names_found", "pages_opened")
COMMANDS = {
    "no_adapter": "devmgmt.msc",
    "adapter_disabled": "ncpa.cpl",
    "not_connected": "ncpa.cpl",
    "automatic_address": "ipconfig /renew",
    "no_address": "ipconfig /all",
    "no_router": "ipconfig /all",
    "router_critical": "ipconfig /all",
    "router_warning": "ping -n 20 ADDRESS",
    "internet_ip_critical": "tracert -d 1.1.1.1",
    "internet_ip_warning": "ping -n 20 1.1.1.1",
    "dns_critical": "nslookup www.microsoft.com 1.1.1.1",
    "dns_this_pc": "ipconfig /all",
    "dns_blocked": "nslookup www.microsoft.com ADDRESS",
    "dns_warning": "nslookup www.microsoft.com",
    "sign_in": "start http://www.msftconnecttest.com/redirect",
    "certificate": "timedate.cpl",
    "web_critical": "curl.exe -I https://www.microsoft.com",
    "web_warning": "curl.exe -I https://www.microsoft.com",
    "own_site": "curl.exe -I ADDRESS",
    "disk_health": 'powershell -Command "Get-PhysicalDisk"',
    "events_disk": 'powershell -Command "Get-PhysicalDisk"',
    "events_hardware": "eventvwr.msc /c:System",
    "events_blue": "perfmon /rel",
    "events_slow": "eventvwr.msc /c:System",
    "events_off": "perfmon /rel",
    "kernel_graphics": "devmgmt.msc",
    "graphics": "devmgmt.msc",
    "drivers": "driverquery /si",
    "update_failures": "start ms-settings:windowsupdate-history",
    "battery": "powercfg /batteryreport",
    "power_plan": "powercfg.cpl",
    "committed": "SystemPropertiesPerformance",
    "stability": "perfmon /rel",
    "services": "services.msc",
    "devices": "devmgmt.msc",
    "antivirus": "start windowsdefender://threat",
    "firewall": "firewall.cpl",
    "bitlocker": "control.exe /name Microsoft.BitLockerDriveEncryption",
    "tpm": "tpm.msc",
    "updates": "start ms-settings:windowsupdate",
    "pending_restart": "start ms-settings:windowsupdate",
    "closings": "perfmon /rel",
    "connection_local": "netsh wlan show interfaces",
    "connection_internet": "pathping -n 1.1.1.1",
    "component_store": "DISM /Online /Cleanup-Image /RestoreHealth",
    "component_store_broken": "start ms-settings:recovery",
    "system_files": "sfc /scannow",
    "file_system": "chkdsk DRIVE: /scan",
    "disk_read": 'powershell -Command "Get-PhysicalDisk"',
    "windows_disk": "start ms-settings:storagesense",
    "other_disks": "explorer.exe shell:MyComputerFolder",
    "memory": "taskmgr",
    "processor": "taskmgr",
    "audio": "services.msc",
    "audio_output": "mmsys.cpl",
    "audio_volume": "start ms-settings:sound",
    "installed_antivirus": "appwiz.cpl",
    "installed_optimizers": "appwiz.cpl",
    "recent": "appwiz.cpl",
    "setting_safe_mode": "msconfig",
    "setting_boot_limits": "msconfig",
    "setting_no_page_file": "SystemPropertiesPerformance",
    "setting_slow_processor": "powercfg.cpl",
    "setting_proxy": "start ms-settings:network-proxy",
    "setting_hosts": r"notepad %SystemRoot%\System32\drivers\etc\hosts",
    "setting_no_updates": (
        r'reg query "HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU"'
    ),
    "setting_no_clock": "timedate.cpl",
}


CONFIDENCE = ("to_watch", "probable", "confirmed")
# Windows says it directly: there is nothing to guess. Any other one is probable.
CONFIRMED = {
    *("no_adapter", "adapter_disabled", "not_connected", "no_address", "no_router", "sign_in"),
    *("dns_this_pc", "disk_health", "events_blue", "services", "devices", "antivirus"),
    *("firewall", "bitlocker", "tpm", "updates", "update_failures", "pending_restart"),
    *("windows_disk", "other_disks", "audio", "audio_output", "audio_volume"),
    *("graphics", "drivers", "battery", "power_plan"),
    *("component_store", "component_store_broken", "system_files", "disk_read"),
    *("setting_safe_mode", "setting_boot_limits", "setting_no_page_file"),
}
# One reading, or something that also happens on a healthy PC.
TO_WATCH = {
    *("router_warning", "internet_ip_warning", "dns_warning", "web_warning", "events_slow"),
    *("events_off", "kernel_graphics", "processor", "committed", "stability"),
    *("installed_optimizers", "recent", "setting_slow_processor", "setting_proxy"),
    *("setting_hosts", "setting_no_updates", "setting_no_clock"),
}
REPEATED = 3  # From here on, something to watch is probable, and something probable, confirmed.
SERIOUS = ("disk_health", "events_disk", "disk_read", "events_hardware")
# What a failing disk or another part may cause.
MAY_COME = (
    *("events_blue", "events_slow", "events_off", "closings", "kernel_graphics", "stability"),
    *("component_store", "component_store_broken", "system_files", "file_system"),
)


# Checks that never find a problem, and say more about one that is there.
SUPPORT = {"windows_disk": ("temporary", "space")}
# A setting that may be behind a failure of the network.
BEHIND = {
    "web_critical": ("setting_proxy", "setting_hosts"),
    "web_warning": ("setting_proxy", "setting_hosts"),
    "sign_in": ("setting_proxy",),
    "certificate": ("setting_no_clock",),
}


@dataclass(frozen=True)
class Evidence:
    """What was seen, how many times and since when. ``data`` is a key of the catalogs."""

    check: str
    data: str
    values: dict[str, int | str] = field(default_factory=dict)


@dataclass(frozen=True)
class Cause:
    """``key`` is a section of the technician catalog."""

    key: str
    check: str
    command: str
    status: str = "warning"
    layer: bool = False  # True for the root cause of the network.
    consequences: tuple[str, ...] = ()  # Checks that failed because of this one.
    unsure: bool = False  # An earlier layer was skipped, so the problem may be there.
    confidence: str = "probable"
    evidence: tuple[Evidence, ...] = ()
    related: str = ""  # Another cause that may be behind this one.


def find(result: ScanResult) -> Cause | None:
    """The problem to fix first."""
    return next(iter(causes(result)), None)


def causes(result: ScanResult, when: Dates | None = None) -> list[Cause]:
    """One cause per problem of the PC, and only one for the whole network.

    The critical ones go first, in the order of the scan, and what is only to watch goes last.
    Two checks that see the same problem are one cause with two pieces of evidence. ``when`` has
    the dates of the events.
    """
    found: dict[str, Cause] = {}
    times: dict[str, int] = {}
    for check in _failed(result, [c for c in result.checks if c.name not in LAYERS]):
        for key, status, seen, count in _problems(check, when or {}):
            known = found.get(key) or Cause(key, check.name, _command(key, check), status)
            if status == "critical":
                known = replace(known, status=status)
            found[key] = replace(known, evidence=(*known.evidence, seen))
            times[key] = max(times.get(key, 0), count)
    if "component_store_broken" in found:
        found.pop("component_store", None)  # The same store, seen by the other tool.
    rated = [
        replace(root, confidence=_confidence(key, times[key], len(root.evidence)))
        for key, root in found.items()
    ]
    serious = next((root.key for root in rated if root.key in SERIOUS), "")
    pc = [replace(root, related=serious) if root.key in MAY_COME else root for root in rated]
    network = [
        replace(root, related=next((key for key in BEHIND.get(root.key, ()) if key in found), ""))
        for root in _network(result, [c for c in result.checks if c.name in LAYERS])
    ]
    pc = [replace(root, evidence=(*root.evidence, *_support(root.key, result))) for root in pc]
    # Something to watch never goes before a problem that is there for sure. A part that is failing
    # goes first even if it was the last to be checked, because its data is at risk.
    return sorted(
        [*pc, *network],
        key=lambda root: (
            root.status != "critical",
            root.confidence == "to_watch",
            root.key not in SERIOUS,
        ),
    )


def _support(key: str, result: ScanResult) -> list[Evidence]:
    return [
        Evidence(check.name, f"data.{check.data}", check.values)
        for check in result.checks
        if check.name in SUPPORT.get(key, ()) and check.status == "ok"
    ]


def _command(key: str, check: Check) -> str:
    return COMMANDS[key].replace("DRIVE", str(check.values.get("drive", "")))


def _problems(check: Check, when: Dates) -> list[tuple[str, str, Evidence, int]]:
    """Cause, status, evidence and how many times.

    The logs of Windows may have several problems, and each one has its own fix.
    """
    values, seen = check.values, Evidence(check.name, f"data.{check.data}", check.values)
    if check.name == "events":
        return [
            (
                f"events_{kind}",
                status,
                _dated(values[kind], values["days"], when.get(kind)),
                values[kind],
            )
            for kind, status in events.KINDS.items()
            if values[kind]
        ]
    if check.name == "kernel_reports":
        keys = {"blue": "events_blue", "hardware": "events_hardware", "graphics": "kernel_graphics"}
        return [
            (key, "critical" if kind == "blue" else "warning", seen, values[kind])
            for kind, key in keys.items()
            if values[kind] >= (kernel.REPEATED if kind == "graphics" else 1)
        ]
    if check.name == "windows_settings":
        keys = [f"setting_{name}" for name in tuning.SETTINGS if values[name]]
        return [(key, check.status, Evidence(check.name, f"{key}.seen"), 1) for key in keys]
    if check.name == "installed":
        wrong = {"antivirus": values["antivirus"] > 1, "optimizers": values["optimizers"] > 0}
        return [(f"installed_{name}", check.status, seen, 1) for name, bad in wrong.items() if bad]
    if check.name == "dumps":
        return [("events_blue", check.status, seen, values["n"])]
    if check.name == "connection":
        key = "connection_local" if check.data == "unstable_local" else "connection_internet"
        return [(key, check.status, seen, 1)]
    if check.data in ("store_broken", "files_unsure"):
        # The second one is Windows saying, from another tool, that its store is damaged.
        broken = check.data == "store_broken"
        key = "component_store_broken" if broken else "component_store"
        return [(key, check.status, seen, 1)]
    return [(check.name, check.status, seen, 1)]


def _dated(n: int, days: int, dates: tuple[int, int] | None) -> Evidence:
    values = {"n": n, "days": days}
    if dates is None:
        return Evidence("events", "root.times", values)
    return Evidence("events", "root.dated", values | {"first": dates[0], "last": dates[1]})


def _confidence(key: str, count: int = 1, sources: int = 1) -> str:
    """More times or a second source make it more certain."""
    base = 2 if key in CONFIRMED else 0 if key in TO_WATCH else 1
    return CONFIDENCE[min(2, base + (count >= REPEATED) + (sources > 1))]


def _failed(result: ScanResult, checks: list[Check]) -> list[Check]:
    """Without the later checks a warning may still be corrected, so it is not a cause yet."""
    counted = ("critical", "warning") if result.complete else ("critical",)
    return [check for check in checks if check.status in counted and not _silent(check)]


def _network(result: ScanResult, checks: list[Check]) -> list[Cause]:
    """The first layer that fails. A warning counts only when nothing fails."""
    found = _failed(result, checks)
    failed = [check for check in found if check.status == "critical"]
    if not found:
        return []
    root = (failed or found)[0]
    key = f"{root.name}_{root.status}" if root.data in COUNTED else root.data
    unsure = any(check.status == "skipped" for check in checks[: checks.index(root)])
    return [
        Cause(
            key,
            root.name,
            COMMANDS[key],
            root.status,
            True,
            tuple(check.name for check in failed[1:]),
            unsure,
            "to_watch" if unsure else _confidence(key),
            (Evidence(root.name, f"data.{root.data}", root.values),),
        )
    ]


def compare_dns(root: Cause, answers: dict[str, bool]) -> Cause:
    """Other DNS servers say if only the one of this PC fails, or all of them."""
    if root.key != "dns_critical" or not answers:
        return root
    key = "dns_this_pc" if any(answers.values()) else "dns_blocked"
    return replace(
        root,
        key=key,
        command=COMMANDS[key].replace("ADDRESS", next(iter(answers))),
        confidence="to_watch" if root.unsure else _confidence(key),
    )


def own_site(site: str) -> Cause:
    """Internet works, but a site of the technician does not open."""
    return Cause("own_site", "web", COMMANDS["own_site"].replace("ADDRESS", site))


def mechanical(result: ScanResult) -> bool:
    """Windows is on a mechanical disk. It is only said when the PC may be slow."""
    slow = result.symptom in ("slow_pc", "full", "manual", "not_sure")
    return slow and any(check.data == "mechanical_disk" for check in result.checks)


def unsettled(result: ScanResult) -> bool:
    """The router is silent, and the internet layer did not say if it works."""
    return any(_silent(check) for check in result.checks)


def _silent(check: Check) -> bool:
    return check.name == "router" and check.status == "warning" and check.values.get("n") == 0
