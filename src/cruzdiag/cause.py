"""The problem to fix first. Technician only: the client edition does not include this module.

In "No internet" each layer needs the one before, so the first that fails is the root cause and
the rest are its consequences. The checks of the PC are independent, so the worst one is the
main problem and the others are also worth a look.

It only reads the results of a scan. The commands are shown to be copied and never run.
"""

from dataclasses import dataclass, replace

from cruzdiag.model import Check
from cruzdiag.scan import ScanResult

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
    "windows_disk": "start ms-settings:storagesense",
    "other_disks": "explorer.exe shell:MyComputerFolder",
    "memory": "taskmgr",
    "processor": "taskmgr",
}


@dataclass(frozen=True)
class Cause:
    """``key`` is a section of the technician catalog."""

    key: str
    check: str
    command: str
    consequences: tuple[str, ...] = ()  # Checks that failed because of this one.
    unsure: bool = False  # An earlier layer was skipped, so the problem may be there.
    also: tuple[str, ...] = ()  # Other problems that do not come from this one.


def find(result: ScanResult) -> Cause | None:
    """The first check that fails is the cause. A warning counts only when nothing fails."""
    checks = result.checks
    failed = [check for check in checks if check.status == "critical"]
    # Without the later checks, a warning may still be corrected.
    warned = [check for check in checks if check.status == "warning" and not _unsettled(check)]
    found = failed or (warned if result.complete else [])
    if not found:
        return None
    root = found[0]
    if result.symptom != "no_internet":
        also = tuple(check.name for check in failed + warned if check is not root)
        return Cause(root.name, root.name, COMMANDS[root.name], also=also)
    key = f"{root.name}_{root.status}" if root.data in COUNTED else root.data
    earlier = checks[: checks.index(root)]
    return Cause(
        key,
        root.name,
        COMMANDS[key],
        tuple(check.name for check in failed[1:]),
        any(check.status == "skipped" for check in earlier),
    )


def compare_dns(root: Cause, answers: dict[str, bool]) -> Cause:
    """Other DNS servers say if only the one of this PC fails, or all of them."""
    if root.key != "dns_critical" or not answers:
        return root
    key = "dns_this_pc" if any(answers.values()) else "dns_blocked"
    return replace(root, key=key, command=COMMANDS[key].replace("ADDRESS", next(iter(answers))))


def own_site(site: str) -> Cause:
    """Internet works, but a site of the technician does not open."""
    return Cause("own_site", "web", COMMANDS["own_site"].replace("ADDRESS", site))


def _unsettled(check: Check) -> bool:
    """A silent router that the internet layer could not confirm or clear."""
    return check.name == "router" and check.values.get("n") == 0
