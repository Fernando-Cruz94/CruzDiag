"""The seven steps of every solution, always the same and in this order.

Cause, preview, confirmation, saving how it was, change, the same check again, and the result.
Nothing starts by itself, and only one solution runs at a time in the whole PC.
"""

import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from cruzdiag import scan, storage
from cruzdiag.crash import log
from cruzdiag.model import Check, Context, Limits, Skipped
from cruzdiag.solutions import changes, fixes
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
TIMEOUT = 1460  # Another CruzDiag did not end in time.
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
    token: str = field(default_factory=lambda: os.urandom(8).hex())

    @property
    def undoable(self) -> bool:
        return any(map(changes.undoable, self.changes))

    @property
    def admin(self) -> bool:
        return any(map(changes.needs_admin, self.changes))


@dataclass
class Outcome:
    result: str
    check: Check | None = None  # The same check, after the change.
    reason: str = ""  # The words of Windows.
    id: str = ""  # In the history. Empty if nothing was written.


class Engine:
    """``step`` is the one that is running, from 1 to 7, for the screen."""

    def __init__(self, folder: Path) -> None:
        self.journal = Journal(folder)
        self.step = 0
        self._plan: Plan | None = None
        self._busy = threading.Lock()

    def prepare(self, cause: str, chosen: Sequence[str] = (), limits: Limits | None = None) -> Plan:
        """Look at how it is now and say what would change. It changes nothing.

        ``chosen`` are the startup programs to turn off. Only the ones that are there count.
        """
        fix = FIXES[cause]
        self._plan = None
        if cause == "startup":
            found = [change for change in _asked(fixes.startup_changes) if change.target in chosen]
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
        self._plan = Plan(fix, found)
        return self._plan

    def prepare_undo(self, number: str) -> Plan:
        """The same changes the other way round, the last one first."""
        self._plan = None
        entry = next((e for e in self.journal.entries() if e.first.id == number), None)
        if entry is None or not can_undo(entry):
            raise NotNow("solve.no_undo")
        back = [change.back() for change in entry.first.changes if changes.valid(change)]
        self._plan = Plan(FIXES[entry.first.fix], back[::-1], number)
        return self._plan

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
            with storage.locked(self.journal.path, "solution"):
                return self._apply(plan, limits)
        except OSError as error:
            if getattr(error, "winerror", None) != TIMEOUT:
                raise
            raise NotNow("solve.busy") from error
        finally:
            self.step = 0
            self._busy.release()

    def _apply(self, plan: Plan, limits: Limits | None) -> Outcome:
        self.step = 4
        try:
            number = self.journal.start(plan.fix.cause, plan.changes, plan.of)
        except OSError as error:  # Without the history nothing could be undone.
            log.warning("history not written: %s", storage.kind(error))
            raise NotNow("solve.not_written") from error
        log.info("solution started: %s%s", plan.fix.cause, " (undo)" if plan.of else "")
        try:
            outcome = self._carry_out(plan, limits)
        except Refused as error:
            outcome = Outcome(FAILED, reason=str(error))
        except Exception:
            self._end(number, FAILED)
            raise
        outcome.id = plan.of or number
        self.step = 7
        self._end(number, outcome.result)
        return outcome

    def _end(self, number: str, result: str) -> None:
        log.info("solution ended: %s", result)
        try:
            self.journal.end(number, result)
        except OSError as error:  # The next time it will say that it was left half done.
            log.warning("history not written: %s", storage.kind(error))

    def _carry_out(self, plan: Plan, limits: Limits | None) -> Outcome:
        left = False
        for position, change in enumerate(plan.changes):
            if position and plan.fix.one_by_one and not plan.of:
                self.step = 6
                if (check := self._again(plan.fix, limits)).status == "ok":
                    return Outcome(SOLVED, check)
            self.step = 5
            left |= not _make(change, undoing=bool(plan.of))
        self.step = 6
        if plan.of:
            # The problem may be back, and that is what an undo is for. It only informs.
            return Outcome(PARTLY if left else UNDONE, self._check(plan.fix, limits))
        check = self._again(plan.fix, limits)
        return Outcome({"ok": SOLVED, "skipped": UNSURE}.get(check.status, NOT_SOLVED), check)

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

    def keep(self, number: str) -> None:
        """Leave what was half done as it is, and stop asking about it."""
        for entry in self.journal.entries():
            if entry.first.id == number and entry.last.outcome == UNFINISHED:
                self.journal.end(entry.last.id, KEPT)

    def unfinished(self) -> list[Entry]:
        return [entry for entry in self.journal.entries() if entry.last.outcome == UNFINISHED]


def _asked(look: Callable[[], list[Change]]) -> list[Change]:
    try:
        return look()
    except Skipped as error:  # Windows did not answer.
        raise NotNow("solve.not_checked") from error


def can_undo(entry: Entry) -> bool:
    """Until an undo ends well. One that was cut in the middle can be done again."""
    if entry.first.fix not in FIXES or entry.last.outcome in (RUNNING, UNDONE, PARTLY):
        return False
    return any(map(changes.valid, entry.first.changes))


def _make(change: Change, undoing: bool) -> bool:
    """Make one change and wait until Windows shows it. False if it was not ours to touch."""
    if not changes.undoable(change):
        changes.KINDS[change.kind].write(change)
        return True
    now = changes.read(change)
    if now == change.after:
        return True
    if now != change.before:
        if undoing:  # It was changed again later, by someone else.
            return False
        raise Refused("")
    changes.KINDS[change.kind].write(change)
    end = time.monotonic() + EFFECT
    while changes.read(change) != change.after:
        if time.monotonic() > end:
            raise Refused("")
        time.sleep(PAUSE)
    return True
