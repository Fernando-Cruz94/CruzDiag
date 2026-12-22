"""What the technician sees after a scan: the causes, and the extra tests that make them precise.

Technician only: the client edition does not include this module. The window and the terminal
both use it, so they always give the same cause.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from cruzdiag import cause, compare
from cruzdiag.scan import ScanResult


@dataclass(frozen=True)
class Explanation:
    causes: list[cause.Cause]  # One per problem. The first is the one to fix first.
    servers: dict[str, bool]  # Other DNS servers, asked only when the one of this PC fails.
    sites: dict[str, str]  # Sites of the technician, opened only when the web layer was tested.
    unsettled: bool  # A silent router that nothing could confirm or clear.
    mechanical: bool  # Not a fault, but it explains a slow PC.
    clean: bool  # Everything was checked and nothing is wrong.

    @property
    def closed(self) -> list[str]:
        return [site for site, answer in self.sites.items() if answer != "open"]


def explain(
    result: ScanResult,
    servers: Sequence[str],
    sites: Sequence[str],
    doing: Callable[[str], None] = lambda key: None,
) -> Explanation:
    """``doing`` receives the text key of what is being tested. Nothing in Windows is changed."""
    causes, answers, opened = cause.causes(result), {}, {}
    if sites and _can_open_sites(result):
        doing("tech.opening_sites")
        opened = compare.open_sites(sites)
    if result.complete and any(root.key == "dns_critical" for root in causes):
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
    )


def _can_open_sites(result: ScanResult) -> bool:
    """After an earlier failure no site can open, so testing them would say nothing."""
    web = next((check for check in result.checks if check.name == "web"), None)
    tested = web and web.status not in ("not_tested", "skipped") and web.data != "sign_in"
    return result.complete and bool(tested)
