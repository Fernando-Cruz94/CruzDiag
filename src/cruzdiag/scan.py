"""Scan engine. It knows nothing about the window: a terminal can use it the same way."""

import threading
import time
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime

from cruzdiag import (
    __version__,
    audio,
    closings,
    disk,
    installed,
    network,
    performance,
    space,
    temporary,
    tuning,
)
from cruzdiag.crash import Problem, doing, log, system
from cruzdiag.model import MODES, Check, Context, Limits, Part, Skipped, Step

# Every check of the Basic level once. The network goes last: when one of its layers fails, the
# rest is not tested, and that must not reach the checks of the PC.
EVERY = tuple(
    {
        step.name: step
        for step in (
            *performance.STEPS,
            closings.STEP,
            *disk.STEPS,
            temporary.STEP,
            space.STEP,
            installed.STEP,
            tuning.STEP,
            *audio.STEPS,
            *network.STEPS,
        )
    }.values()
)
PLANS: dict[str, Sequence[Step]] = {
    "no_internet": (tuning.STEP, *network.STEPS),
    "slow_pc": (*performance.STEPS, installed.STEP, tuning.STEP),
    "low_disk": (*disk.STEPS, temporary.STEP, space.STEP),
    # Without memory or without space, programs close too.
    "apps_closing": (
        closings.STEP,
        *(step for step in performance.STEPS if step.name in ("memory", "windows_disk")),
        tuning.STEP,
    ),
    "no_audio": audio.STEPS,
    "not_sure": EVERY,
}
KNOWN_PART = 0.05  # Before this, the pace of a check says little.
SLOWEST = 10  # Times slower than usual, at most: one stuck check must not say hours.
NETWORK = {step.name for step in network.STEPS}


@dataclass
class ScanResult:
    """What the scan found."""

    symptom: str
    total: int
    checks: list[Check] = field(default_factory=list)
    finished_at: datetime = field(default_factory=datetime.now)
    problems: list[Problem] = field(default_factory=list)  # Errors of CruzDiag itself.
    mode: str = "quick"
    steps: tuple[str, ...] = ()  # Every check of the scan, also the ones that were not reached.

    @property
    def complete(self) -> bool:
        return len(self.checks) == self.total and not any(p.step == "scan" for p in self.problems)

    @property
    def offline(self) -> bool:
        """True when a network layer failed, so email cannot go out from this PC."""
        return any(c.name in NETWORK and c.status == "critical" for c in self.checks)

    @property
    def to_review(self) -> int:
        return self.count("warning") + self.count("critical")

    def count(self, status: str) -> int:
        return sum(check.status == status for check in self.checks)

    def to_dict(self) -> dict:
        return {
            "symptom": self.symptom,
            "mode": self.mode,
            "total": self.total,
            "completed": len(self.checks),
            "complete": self.complete,
            "offline": self.offline,
            "to_review": self.to_review,
            "skipped": self.count("skipped"),
            "checks": [asdict(check) for check in self.checks],
            "problems": [asdict(problem) for problem in self.problems],
        }


class Cancelled(Exception):
    """The scan was stopped before this work ended."""


def attempt[T](work: Callable[[Context], T], shared: Context, limit: float) -> T:
    """Do ``work`` for ``limit`` seconds at most. Its errors come out as they are.

    A late worker may still be inside Windows, so it has its own context, and what it learned
    only reaches ``shared`` when it ends in time.
    """
    context, answer = Context(shared.limits, shared.days), []
    context.facts = deepcopy(shared.facts)
    shared.part = context.part

    def run() -> None:
        try:
            answer.append((work(context), None))
        except Exception as error:
            answer.append((None, error))

    worker = threading.Thread(target=run, daemon=True)
    end = time.monotonic() + limit
    worker.start()
    while worker.is_alive() and not shared.cancel.is_set():
        remaining = end - time.monotonic()
        if remaining <= 0:
            break
        worker.join(min(0.05, remaining))
    if shared.cancel.is_set():
        context.cancel.set()
        raise Cancelled
    if worker.is_alive() or not answer:
        context.cancel.set()
        raise Skipped("too_long")
    result, error = answer[0]
    if error is None or isinstance(error, Skipped):
        shared.facts = context.facts
    if error is not None:
        raise error
    return result


@dataclass(frozen=True)
class Event:
    """A line of the scan log that the technician sees. It has no personal data: see ``Check``."""

    time: datetime
    check: Check
    corrected: bool = False  # A later check changed this result.


class ScanSession:
    """Runs one scan in a thread that ends with the scan.

    ``record`` writes the crash report of an error inside CruzDiag. ``limits`` are the ones the
    technician chose; the client edition always uses the default ones.
    """

    def __init__(
        self,
        symptom: str,
        steps: Sequence[Step] | None = None,
        record: Callable[[Exception, str], Problem] | None = None,
        limits: Limits | None = None,
        mode: str = "quick",
    ) -> None:
        self._record = record
        self.steps = PLANS[symptom] if steps is None else steps
        self._context = Context(limits, MODES[mode])
        names = tuple(step.name for step in self.steps)
        self.result = ScanResult(symptom, len(names), mode=mode, steps=names)
        self.events: list[Event] = []
        self._start = self._step_start = time.monotonic()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        start = time.monotonic()
        name = f"{self.result.symptom} ({self.result.mode})"
        log.info("scan started: %s, CruzDiag %s, %s", name, __version__, system())
        try:
            self._run_steps()
        except Exception as error:  # The result stays incomplete, and says so.
            self._report(error, "scan")
        self.result.finished_at = datetime.now()
        done, total = len(self.result.checks), self.result.total
        cancelled = self._context.cancel.is_set() and not self.result.complete
        word = "cancelled" if cancelled else "ended"
        log.info("scan %s: %s of %s checks in %.1f s", word, done, total, time.monotonic() - start)

    def _report(self, error: Exception, step: str) -> None:
        if self._record:
            try:
                self.result.problems.append(self._record(error, step))
            except Exception as failure:
                # A broken reporter must not trigger a second report or stop the scan.
                log.error("report failed for %s: %s", step, type(failure).__name__)

    def _run_steps(self) -> None:
        checks, blocked = self.result.checks, False
        for step in self.steps:
            if self._context.cancel.is_set():
                break
            if blocked and step.layer:
                checks.append(Check(step.name, "earlier_failed", "not_tested"))
                self.events.append(Event(datetime.now(), checks[-1]))
                log.info("check %s", _brief(checks[-1]))
                continue
            start = self._step_start = time.monotonic()
            doing(step.name)
            check = self._do(step)
            doing("")
            self._context.part = Part()
            if check is None:
                log.info("check %s: cancelled in %.1f s", step.name, time.monotonic() - start)
                break
            checks.append(check)
            self.events.append(Event(datetime.now(), check))
            log.info("check %s in %.1f s", _brief(check), time.monotonic() - start)
            if step.after:
                corrected = list(checks)
                step.after(corrected)
                for old, new in zip(checks, corrected, strict=True):
                    if new != old:
                        self.events.append(Event(datetime.now(), new, corrected=True))
                        log.info("corrected %s", _brief(new))
                checks[:] = corrected
            blocked |= step.layer and check.status == "critical"

    def _do(self, step: Step) -> Check | None:
        """Result of one step, or None if the scan was cancelled. A failure never stops it."""
        try:
            check = attempt(step.run, self._context, step.limit)
            if not isinstance(check, Check) or check.name != step.name:
                raise ValueError("Invalid check result")
            return check
        except Cancelled:
            return None
        except Skipped as skipped:
            return Check(step.name, skipped.reason, "skipped")
        except Exception as error:  # One broken check must not end the scan.
            self._report(error, step.name)
            return Check(step.name, "check_failed", "skipped")

    @property
    def facts(self) -> dict:
        """What Windows answered. It may have names: only for the technician's screen."""
        return self._context.facts

    def progress(self) -> dict:
        running = self._thread.is_alive()
        done, part = len(self.result.checks), self._context.part.done
        return {
            "running": running,
            "done": done,
            "total": self.result.total,
            "current": self.steps[min(done, self.result.total - 1)].name if self.steps else "",
            "part": int(part * 100),  # Percent of the current check, or 0 if it does not say it.
            "seconds_left": self._seconds_left(done, part)
            if running and done < self.result.total
            else 0,
        }

    def _seconds_left(self, done: int, part: float) -> int:
        current, *others = self.steps[done:]
        pace = self._pace(done)
        left = current.seconds * pace
        if part >= KNOWN_PART:  # Its own pace is better than the usual time.
            left = (time.monotonic() - self._step_start) * (1 - part) / part
        return max(1, round(left + pace * sum(step.seconds for step in others)))

    def _pace(self, done: int) -> float:
        """How much slower than usual this PC is, by the checks that it already finished."""
        usual = sum(step.seconds for step in self.steps[:done])
        if usual < 1:  # Too little to know.
            return 1
        return min(SLOWEST, max(1, (self._step_start - self._start) / usual))

    def cancel(self) -> None:
        self._context.cancel.set()
        self.wait()

    def wait(self, seconds: float = 10) -> None:
        self._thread.join(timeout=seconds)


def _brief(check: Check) -> str:
    """Text for the log. It only has catalog keys, never personal data."""
    return f"{check.name}: {check.status} ({check.data})"


def seconds(steps: Sequence[Step]) -> int:
    return max(1, round(sum(step.seconds for step in steps)))


def estimate_seconds(symptom: str) -> int:
    """Estimated time shown before the scan starts."""
    return seconds(PLANS[symptom])
