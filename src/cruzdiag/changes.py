"""What changed between two scans of a PC. Technician only."""

from collections.abc import Sequence
from dataclasses import dataclass

from cruzdiag import cause, tuning
from cruzdiag.identity import Identity
from cruzdiag.model import Check
from cruzdiag.scan import ScanResult

RANK = {"ok": 0, "warning": 1, "critical": 2}  # The others say nothing about the PC.
ORDER = ("worse", "fixed", "better", "unknown", "same")
# These checks find several of these, so its status does not say which one is there.
LOGS = {
    *("events_disk", "events_hardware", "events_blue", "events_slow", "events_off"),
    "kernel_graphics",
}
MANY = LOGS | {"installed_antivirus", "installed_optimizers"}
MANY |= {f"setting_{name}" for name in tuning.SETTINGS}
# The logs of Windows keep a failure for weeks, so it is still there after it is fixed.
FROM_LOGS = LOGS | {"closings", "recent", "stability", "update_failures"}


@dataclass(frozen=True)
class Scan:
    result: ScanResult
    causes: Sequence[cause.Cause]
    who: Identity


@dataclass(frozen=True)
class Changes:
    before: Scan
    after: Scan
    checks: list[tuple[str, Check | None, Check | None]]  # What changed, before and after.
    same: int  # Checks with the same status in both.
    solved: list[str]  # Keys of the causes.
    still: list[str]
    new: list[str]
    not_checked: list[str]  # They were there, and the second scan did not look at them.
    other_pc: bool
    from_logs: bool


def _kind(before: Check | None, after: Check | None) -> str:
    old, new = (RANK.get(check.status) if check else None for check in (before, after))
    if old is None or new is None:
        return "unknown"
    if old == new:
        return "same"
    return "worse" if new > old else "better" if new else "fixed"


def _family(root: cause.Cause) -> str:
    """The same problem can be more or less precise in each scan, and then its key changes."""
    if root.key in MANY or root.key == "own_site":
        return root.key
    return "component_store" if root.key.startswith("component_store") else root.check


def compare(one: Scan, other: Scan) -> Changes:
    """The older scan is always the first one."""
    before, after = sorted((one, other), key=lambda scan: scan.result.finished_at)
    old, new = ({c.name: c for c in scan.result.checks} for scan in (before, after))
    rows = [(_kind(old.get(n), new.get(n)), old.get(n), new.get(n)) for n in {**old, **new}]
    had, has = ({_family(r): r.key for r in scan.causes} for scan in (before, after))
    gone = {_family(root): root for root in before.causes if _family(root) not in has}
    solved = [root.key for root in gone.values() if _looked(root, after.result, new)]
    still = [key for family, key in has.items() if family in had]
    return Changes(
        before,
        after,
        sorted((row for row in rows if row[0] != "same"), key=lambda row: ORDER.index(row[0])),
        sum(row[0] == "same" for row in rows),
        solved,
        still,
        [key for family, key in has.items() if family not in had],
        [root.key for root in gone.values() if root.key not in solved],
        _different(before.who, after.who),
        any(key in FROM_LOGS for key in still),
    )


def _looked(root: cause.Cause, result: ScanResult, new: dict[str, Check]) -> bool:
    """Solved only if the second scan ended and looked at every place where it was seen."""
    if not result.complete or root.key == "own_site":
        return False
    good = RANK if root.key in MANY else ("ok",)
    support = cause.SUPPORT.get(root.key, ())
    seen = {e.check for e in root.evidence if e.check not in support} or {root.check}
    return all(name in new and new[name].status in good for name in seen)


def _different(one: Identity, other: Identity) -> bool:
    """Hidden names cannot be compared, but the model can."""
    pairs = ((one.pc, other.pc), (one.model, other.model))
    return any(a and b and a.casefold() != b.casefold() for a, b in pairs)
