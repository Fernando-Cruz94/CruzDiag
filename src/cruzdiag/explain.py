"""What the technician sees after a scan: the causes, and the extra tests that make them precise.

Technician only: the client edition does not include this module. The window and the terminal
both use it, so they always give the same cause.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from cruzdiag import cause, compare, events
from cruzdiag.scan import ScanResult

# From here on, the prevention part gives advice. These are not limits of a problem.
BATTERY_TIRED = 80  # Percent of its first capacity.
GRAPHICS_OLD = 24  # Months.
MANY_STARTUP = 10
MUCH_TEMPORARY = 5  # GB. Also of what can be recovered without losing anything.


@dataclass(frozen=True)
class Explanation:
    causes: list[cause.Cause]  # One per problem. The first is the one to fix first.
    servers: dict[str, bool]  # Other DNS servers, asked only when the one of this PC fails.
    sites: dict[str, str]  # Sites of the technician, opened only when the web layer was tested.
    unsettled: bool  # A silent router that nothing could confirm or clear.
    mechanical: bool  # Not a fault, but it explains a slow PC.
    clean: bool  # Everything was checked and nothing is wrong.
    conclusion: list[str]  # Keys of ``verdict.*``. Not in the Quick mode, and never a promise.
    care: list[tuple[str, dict]]  # Keys of ``care.*`` with their values: advice, not problems.

    @property
    def closed(self) -> list[str]:
        return [site for site, answer in self.sites.items() if answer != "open"]


def explain(
    result: ScanResult,
    servers: Sequence[str],
    sites: Sequence[str],
    doing: Callable[[str], None] = lambda key: None,
    facts: dict | None = None,
) -> Explanation:
    """``doing`` receives the text key of what is being tested. Nothing in Windows is changed."""
    causes, answers, opened = cause.causes(result, events.when(facts or {})), {}, {}
    if sites and _can_open_sites(result):
        doing("tech.opening_sites")
        opened = compare.open_sites(sites)
    if servers and result.complete and any(root.key == "dns_critical" for root in causes):
        doing("tech.asking_dns")
        answers = compare.ask_servers(servers)
        causes = [cause.compare_dns(root, answers) for root in causes]
    closed = [site for site, answer in opened.items() if answer != "open"]
    # With a problem in the network, the site is not to blame.
    if closed and not any(root.layer for root in causes):
        causes.append(cause.own_site(closed[0]))
    return Explanation(
        causes,
        answers,
        opened,
        cause.unsettled(result),
        cause.mechanical(result),
        not causes and result.complete and result.count("ok") == result.total,
        conclude(result, causes),
        care(result),
    )


def conclude(result: ScanResult, causes: Sequence[cause.Cause]) -> list[str]:
    """What all of it means together. It never says that something will work."""
    if result.mode == "quick":
        return []
    found = []
    keys = {root.key for root in causes}
    if keys & {"disk_health", "events_disk", "disk_read"}:
        found.append("copy_now")
    broken = any(root.key == "disk_health" and root.status == "critical" for root in causes)
    if broken or keys & {"events_hardware", "disk_read"}:
        found.append("physical")
    elif not result.complete:
        found.append("incomplete")
    elif "component_store_broken" in keys:
        found.append("repair_install")
    elif causes and "events_disk" not in keys:
        found.append("fixable")
    elif not causes:
        found.append("partial" if result.count("skipped") else "fine")
    return found


def care(result: ScanResult) -> list[tuple[str, dict]]:
    """Advice so that it does not fail later. None of these is a problem today."""
    if result.mode == "quick" or not result.complete:
        return []
    values = {check.name: check.values for check in result.checks if check.status == "ok"}

    def at_least(check: str, value: str, least: int) -> bool:
        return values.get(check, {}).get(value, 0) >= least

    found: list[tuple[str, dict]] = [("backup", {})]
    if 0 < values.get("battery", {}).get("n", 100) < BATTERY_TIRED:
        found.append(("battery", {"n": values["battery"]["n"]}))
    if at_least("graphics", "months", GRAPHICS_OLD):
        found.append(("graphics", {"months": values["graphics"]["months"]}))
    if at_least("drivers", "old", 1):
        found.append(("drivers", {"n": values["drivers"]["old"]}))
    if at_least("updates", "drivers", 1) or at_least("updates", "optional", 1):
        offered = values["updates"]["drivers"] + values["updates"]["optional"]
        found.append(("updates", {"n": offered}))
    if at_least("startup", "n", MANY_STARTUP):
        found.append(("startup", {"n": values["startup"]["n"]}))
    clean = next((c for c in result.checks if c.data == "temporary_gb"), None)
    if clean and clean.values["n"] >= MUCH_TEMPORARY:
        found.append(("temporary", {"n": clean.values["n"]}))
    if at_least("space", "free", MUCH_TEMPORARY):
        found.append(("space", {"n": values["space"]["free"]}))
    if at_least("installed", "maker", 1):
        found.append(("maker", {"n": values["installed"]["maker"]}))
    return found


def _can_open_sites(result: ScanResult) -> bool:
    """After an earlier failure no site can open, so testing them would say nothing."""
    web = next((check for check in result.checks if check.name == "web"), None)
    tested = web and web.status not in ("not_tested", "skipped") and web.data != "sign_in"
    return result.complete and bool(tested)
