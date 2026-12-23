"""The problem to fix first. Technician only: the client edition does not include this module.

Each layer of the network needs the one before, so the first that fails is the root cause and
the rest are its consequences. The checks of the PC are independent, so each one is its own
problem. The full diagnosis has both.

It only reads the results of a scan. The commands are shown to be copied and never run.
"""

from dataclasses import dataclass, replace

from cruzdiag import events
from cruzdiag.model import Check
from cruzdiag.network import STEPS
from cruzdiag.scan import ScanResult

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
    "services": "services.msc",
    "devices": "devmgmt.msc",
    "antivirus": "start windowsdefender://threat",
    "firewall": "firewall.cpl",
    "bitlocker": "control.exe /name Microsoft.BitLockerDriveEncryption",
    "tpm": "tpm.msc",
    "updates": "start ms-settings:windowsupdate",
    "pending_restart": "start ms-settings:windowsupdate",
    "closings": "perfmon /rel",
    "windows_disk": "start ms-settings:storagesense",
    "other_disks": "explorer.exe shell:MyComputerFolder",
    "memory": "taskmgr",
    "processor": "taskmgr",
    "audio": "services.msc",
    "audio_output": "mmsys.cpl",
    "audio_volume": "start ms-settings:sound",
}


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


def find(result: ScanResult) -> Cause | None:
    """The problem to fix first."""
    return next(iter(causes(result)), None)


def causes(result: ScanResult) -> list[Cause]:
    """One cause per problem of the PC, and only one for the whole network.

    The critical ones go first, in the order of the scan.
    """
    pc = [
        Cause(key, check.name, COMMANDS[key], status)
        for check in _failed(result, [c for c in result.checks if c.name not in LAYERS])
        for key, status in _problems(check)
    ]
    network = _network(result, [c for c in result.checks if c.name in LAYERS])
    return sorted([*pc, *network], key=lambda cause: cause.status != "critical")


def _problems(check: Check) -> list[tuple[str, str]]:
    """Cause and status. The log of Windows may have several problems, and each has its own fix."""
    if check.name != "events":
        return [(check.name, check.status)]
    return [(f"events_{kind}", st) for kind, st in events.KINDS.items() if check.values[kind]]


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
    return [
        Cause(
            key,
            root.name,
            COMMANDS[key],
            root.status,
            True,
            tuple(check.name for check in failed[1:]),
            any(check.status == "skipped" for check in checks[: checks.index(root)]),
        )
    ]


def compare_dns(root: Cause, answers: dict[str, bool]) -> Cause:
    """Other DNS servers say if only the one of this PC fails, or all of them."""
    if root.key != "dns_critical" or not answers:
        return root
    key = "dns_this_pc" if any(answers.values()) else "dns_blocked"
    return replace(root, key=key, command=COMMANDS[key].replace("ADDRESS", next(iter(answers))))


def own_site(site: str) -> Cause:
    """Internet works, but a site of the technician does not open."""
    return Cause("own_site", "web", COMMANDS["own_site"].replace("ADDRESS", site))


def mechanical(result: ScanResult) -> bool:
    """Windows is on a mechanical disk. It is only said when the PC may be slow."""
    slow = result.symptom in ("slow_pc", "full", "manual")
    return slow and any(check.data == "mechanical_disk" for check in result.checks)


def unsettled(result: ScanResult) -> bool:
    """The router is silent, and the internet layer did not say if it works."""
    return any(_silent(check) for check in result.checks)


def _silent(check: Check) -> bool:
    return check.name == "router" and check.status == "warning" and check.values.get("n") == 0
