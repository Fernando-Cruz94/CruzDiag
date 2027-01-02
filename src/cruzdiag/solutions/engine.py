"""The seven steps of every solution, always the same and in this order.

Cause, preview, confirmation, saving how it was, change, the same check again, and the result.
Nothing starts by itself, and only one solution runs at a time in the whole PC.
"""

import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from cruzdiag import health, scan, storage
from cruzdiag.crash import log
from cruzdiag.model import MB, Check, Context, Limits, Skipped
from cruzdiag.solutions import changes, fixes, system
from cruzdiag.solutions.changes import Change
from cruzdiag.solutions.fixes import FIXES, Fix
from cruzdiag.solutions.journal import (
    FAILED,
    KEPT,
    NOT_SOLVED,
    PARTLY,
    RUNNING,
    SOLVED,
    UNDONE,
    UNFINISHED,
    UNSURE,
    Entry,
    Journal,
)
from cruzdiag.solutions.system import Refused

EFFECT = 30  # Seconds that Windows may take to show a change.
PAUSE = 0.5
PRACTICE = "practice"  # Nothing was changed, so it is not in the history.


class NotNow(Exception):
    """It cannot be done now. ``key`` is a text of the catalog."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


@dataclass
class Plan:
    """What was shown before the confirmation. Only this is done, and only once."""

    fix: Fix
    changes: list[Change]
    of: str = ""  # The solution that it undoes.
    disk_unknown: bool = False  # Nobody could tell whether the disk is failing.
    token: str = field(default_factory=lambda: os.urandom(8).hex())

    @property
    def undoable(self) -> bool:
        return any(map(changes.undoable, self.changes))

    @property
    def lost(self) -> bool:
        return any(changes.KINDS[change.kind].lost for change in self.changes)

    @property
    def admin(self) -> bool:
        return any(map(changes.needs_admin, self.changes))


@dataclass
class Outcome:
    result: str
    check: Check | None = None  # The same check, after the change.
    reason: str = ""  # The words of Windows.
    key: str = ""  # Or a text of the catalog, if it was CruzDiag that stopped.
    id: str = ""  # In the history. Empty if nothing was written.
    made: list[int] | None = None  # Positions of the changes of the plan that were made.
    stopped: int = 0  # The step where it failed.
    recovered: int | None = None  # MB, when it was a cleaning. It is measured again.
    free: tuple[int, int] | None = None  # MB of the Windows disk, before and after.
    written: bool = True  # Whether the end reached the history.


class Engine:
    """``step`` is the one that is running, from 1 to 7, for the screen."""

    def __init__(self, folder: Path) -> None:
        self.journal = Journal(folder)
        self.step = 0
        self._plan: Plan | None = None
        self._busy = threading.Lock()

    def prepare(self, cause: str, chosen: Sequence[str] = (), limits: Limits | None = None) -> Plan:
        """Look at how it is now and say what would change. It changes nothing.

        ``chosen`` are the programs to turn off or the places to clean. Only the ones that are
        there count.
        """
        fix = FIXES[cause]
        self._plan = None
        unknown = fix.heavy and not self._need_good_disk(limits)
        if fix.choices:
            found = [change for change in _asked(fix.choices) if change.target in chosen]
        else:
            check = self._check(fix, limits)
            if check.status == "skipped":
                raise NotNow("solve.not_checked")
            if check.status == "ok":
                raise NotNow("solve.already_fine")
            if check.data not in fix.data:
                raise NotNow("solve.another_cause")
            found = _asked(lambda: fix.find(check))
        if not found:
            raise NotNow("solve.nothing_to_change")
        self._plan = Plan(fix, found, disk_unknown=unknown)
        return self._plan

    def _need_good_disk(self, limits: Limits | None) -> bool:
        """False if it is not known: without an administrator Windows does not say it."""
        try:
            check = scan.attempt(health.STEP.run, Context(limits), health.STEP.limit)
        except Skipped:
            return False
        if check.status == "critical":
            raise NotNow("solve.disk_failing")
        return True

    def prepare_undo(self, number: str) -> Plan:
        """The same changes the other way round, the last one first."""
        self._plan = None
        fix, back = self._back(number)
        # The technician confirms what Windows says, because the history is only a file.
        back = _asked(lambda: [changes.named(change) for change in back])
        self._plan = Plan(fix, back, number)
        return self._plan

    def _back(self, number: str) -> tuple[Fix, list[Change]]:
        entry = next((e for e in self.journal.entries() if e.first.id == number), None)
        if entry is not None and entry.replaced:
            raise NotNow("solve.undo_newer")
        if entry is None or not can_undo(entry):
            raise NotNow("solve.no_undo")
        back = [change.back() for change in entry.left if changes.valid(change)]
        return FIXES[entry.first.fix], back[::-1]

    def _still_the_same(self, plan: Plan) -> bool:
        """Another CruzDiag may have undone it, or solved it again, since the preview."""
        try:
            fix, back = self._back(plan.of)
        except NotNow:
            return False
        same = [replace(change, shown="") for change in plan.changes]
        return fix is plan.fix and same == [replace(change, shown="") for change in back]

    def forget(self) -> None:
        """What was shown can no longer be applied."""
        self._plan = None

    def apply(self, token: str, practice: bool = False, limits: Limits | None = None) -> Outcome:
        """Do what ``prepare`` showed. Raises NotNow, and then nothing was changed."""
        plan, self._plan = self._plan, None
        if plan is None or plan.token != token:
            raise NotNow("solve.look_again")
        if not self._busy.acquire(blocking=False):
            raise NotNow("solve.busy")
        try:
            if practice:
                self.step = 7
                return Outcome(PRACTICE)
            # Another CruzDiag may be open. Windows frees this if one of them closes badly.
            with storage.mutex("solution"):
                return self._apply(plan, limits)
        except storage.Busy as error:
            raise NotNow("solve.busy") from error
        finally:
            self.step = 0
            self._busy.release()

    def _apply(self, plan: Plan, limits: Limits | None) -> Outcome:
        self.step = 4
        try:
            if plan.of and not self._still_the_same(plan):
                raise NotNow("solve.look_again")
            number = self.journal.start(plan.fix.cause, plan.changes, plan.of)
        except OSError as error:  # Without the history nothing could be undone.
            log.warning("history not written: %s", storage.kind(error))
            raise NotNow("solve.not_written") from error
        log.info("solution started: %s%s", plan.fix.cause, " (undo)" if plan.of else "")
        made: list[int] = []
        sizes: list[int | None] = []
        before = _free() if plan.lost else None
        try:
            if plan.of:
                result, check = self._undo(plan, limits, made)
            else:
                result, check = self._solve(plan, limits, made, sizes)
            outcome = Outcome(result, check)
        except Refused as error:
            outcome = Outcome(FAILED, reason=str(error), key=error.key, stopped=self.step)
        except Exception:
            self._end(number, FAILED, made)
            raise
        outcome.recovered = _recovered(plan, made, sizes)
        if before is not None and (after := _free()) is not None:
            outcome.free = before, after
        outcome.id, outcome.made = plan.of or number, made
        self.step = 7
        outcome.written = self._end(number, outcome.result, made, outcome.recovered)
        return outcome

    def _end(self, number: str, result: str, made: list[int], recovered: int | None = None) -> bool:
        log.info("solution ended: %s", result)
        try:
            self.journal.end(number, result, made, recovered)
        except OSError as error:  # If CruzDiag closes now, it will look as left half done.
            log.warning("history not written: %s", storage.kind(error))
            self.journal.hold(number, result, made, recovered)
            return False
        return True

    def _solve(
        self, plan: Plan, limits: Limits | None, made: list[int], sizes: list[int | None]
    ) -> tuple[str, Check]:
        """It stops at the first change that Windows does not allow.

        ``sizes`` gets what each place had just before cleaning it, because the preview may have
        been on the screen for a long time.
        """
        for position, change in enumerate(plan.changes):
            if position and plan.fix.one_by_one:
                self.step = 6
                if (check := self._again(plan.fix, limits)).status == "ok":
                    return SOLVED, check
            self.step = 5
            if change.kind == "clean":
                sizes.append(_size_of([change]))
            _make(change, undoing=False)
            made.append(position)
        self.step = 6
        check = self._again(plan.fix, limits)
        return {"ok": SOLVED, "skipped": UNSURE}.get(check.status, NOT_SOLVED), check

    def _undo(self, plan: Plan, limits: Limits | None, made: list[int]) -> tuple[str, Check]:
        """It gives back all that it can, also when Windows does not allow one of them."""
        self.step, refused = 5, None
        for position, change in enumerate(plan.changes):
            try:
                if _make(change, undoing=True):
                    made.append(position)
            except Refused as error:
                refused = refused or error
        if refused:
            raise refused
        self.step = 6
        # The problem may be back, and that is what an undo is for. It only informs.
        result = UNDONE if len(made) == len(plan.changes) else PARTLY
        return result, self._check(plan.fix, limits)

    def _check(self, fix: Fix, limits: Limits | None) -> Check:
        """The same check of the scan, with nothing remembered."""
        try:
            return scan.attempt(fix.step.run, Context(limits), fix.step.limit)
        except Skipped as skipped:
            return Check(fix.step.name, skipped.reason, "skipped")

    def _again(self, fix: Fix, limits: Limits | None) -> Check:
        """Windows may need some seconds, for example to connect to the network."""
        end = time.monotonic() + fix.patience
        while (check := self._check(fix, limits)).status != "ok" and time.monotonic() < end:
            time.sleep(PAUSE)
        return check

    def keep(self, attempt: str) -> None:
        """Leave what was half done as it is, and stop asking about it.

        ``attempt`` is the solution or the undo that was shown. If another one was cut later,
        nobody has seen that yet. Raises NotNow.
        """
        try:
            with storage.mutex("solution"):
                if attempt not in [entry.last.id for entry in self.unfinished()]:
                    raise NotNow("solve.look_again")
                self.journal.end(attempt, KEPT)
        except storage.Busy as error:
            raise NotNow("solve.busy") from error

    def unfinished(self) -> list[Entry]:
        return [entry for entry in self.journal.entries() if entry.last.outcome == UNFINISHED]


def _free() -> int | None:
    try:
        return system.free_space() // MB
    except Refused:
        return None


def _size_of(cleaned: list[Change]) -> int | None:
    """MB. None if Windows did not say it."""
    try:
        return fixes.still_there(cleaned)
    except (Refused, Skipped):
        return None


def _recovered(plan: Plan, made: list[int], sizes: list[int | None]) -> int | None:
    """What was there before, less what is still there. None if it is not known."""
    if not plan.lost or None in sizes:
        return None
    # The one that failed may have deleted something too.
    cleaned = [change for change in plan.changes[: len(made) + 1] if change.kind == "clean"]
    left = _size_of(cleaned)
    return None if left is None else max(0, sum(sizes) - left)


def _asked(look: Callable[[], list[Change]]) -> list[Change]:
    try:
        return look()
    except Skipped as error:  # Windows did not answer.
        raise NotNow("solve.not_checked") from error


def can_undo(entry: Entry) -> bool:
    """Until an undo ends well. One that was cut in the middle can be done again."""
    if entry.replaced or entry.first.fix not in FIXES:
        return False
    if entry.last.outcome in (RUNNING, UNDONE, PARTLY):
        return False
    return any(map(changes.valid, entry.left))


def _make(change: Change, undoing: bool) -> bool:
    """Make one change and wait until Windows shows it. False if it was not ours to touch."""
    if not changes.undoable(change):
        changes.KINDS[change.kind].write(change)
        return True
    end = time.monotonic() + EFFECT
    # What an earlier CruzDiag asked for may not have ended yet.
    while changes.moving(now := changes.read(change)) and time.monotonic() < end:
        time.sleep(PAUSE)
    if changes.moving(now):  # Nobody else changed it, so it can be tried again.
        raise Refused("")
    if now == change.after:
        return True
    if now != change.before:
        if undoing:  # It was changed again later, by someone else.
            return False
        raise Refused(key="solve.look_again")
    changes.KINDS[change.kind].write(change)
    end = time.monotonic() + EFFECT
    while changes.read(change) != change.after:
        if time.monotonic() > end:
            raise Refused("")
        time.sleep(PAUSE)
    return True
