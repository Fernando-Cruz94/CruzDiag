"""Pieces shared by the scan engine and the checks."""

import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from cruzdiag.crash import log

LEVELS = ("basic", "advanced")
# How far a scan looks, and how many days back it reads the logs of Windows.
MODES = {"quick": 7, "full": 30, "deep": 30}
PUBLIC_IPS = ("1.1.1.1", "8.8.8.8")  # Cloudflare and Google.
MB, GB = 1024**2, 1024**3  # Windows labels binary sizes as MB and GB.


@dataclass(frozen=True)
class Check:
    """Result of one check.

    ``name`` and ``data`` are catalog keys (``check.*`` and ``data.*``). ``values`` fills the
    data text and only holds counts and drive letters, so a report can never leak an address
    or a name.
    """

    name: str
    data: str
    status: str  # ok, warning, critical, skipped or not_tested
    values: dict[str, int | str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in ("ok", "warning", "critical", "skipped", "not_tested"):
            raise ValueError("Invalid check status")
        for key, value in self.values.items():
            if key == "drive":
                if isinstance(value, str) and len(value) == 1 and "A" <= value <= "Z":
                    continue
            elif type(value) is int and value >= 0:
                continue
            raise ValueError("A check can only hold counts and drive letters")


class Skipped(Exception):
    """A check could not be done. ``reason`` is a ``data.*`` key."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Limits:
    """Where Warning and Critical start: the only place with these figures.

    For the disk it is free space, and a drive is low only below both: 10% of a 2 TB disk is
    still plenty of space. Memory and processor are the percent in use.
    """

    disk_percent: tuple[int, int] = (10, 5)
    disk_gb: tuple[int, int] = (50, 10)
    memory: tuple[int, int] = (85, 95)
    processor: tuple[int, int] = (85, 95)

    def __post_init__(self) -> None:
        for name, values in vars(self).items():
            if len(values) != 2 or any(type(value) is not int for value in values):
                raise ValueError(f"{name} needs two whole numbers")
            warning, critical = values
            first, last = (critical, warning) if name.startswith("disk") else values
            if not 1 <= first < last <= (100_000 if name == "disk_gb" else 100):
                raise ValueError(f"{name}: {warning}, {critical}")


@dataclass
class Part:
    """How much of one check is done. Only the long checks say it."""

    done: float = 0.0


class Context:
    """What the checks of one scan share."""

    def __init__(self, limits: Limits | None = None, days: int = MODES["quick"]) -> None:
        self.limits = limits or Limits()
        self.days = days  # How far back to read the logs of Windows.
        self.cancel = threading.Event()
        self.facts: dict = {}
        self.part = Part()

    def tell(self, done: float) -> None:
        """How much of the current check is done, from 0 to 1. It never goes back."""
        self.part.done = min(1.0, max(self.part.done, done))

    def run(self, command: list[str], timeout: float) -> str:
        """Run a read-only system command; it is stopped on cancel or when time runs out."""
        if self.cancel.is_set() or timeout <= 0:
            raise Skipped("too_long")
        # The log gets the program name and its code, never the arguments or the output.
        name, end = Path(command[0]).name, time.monotonic() + timeout
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            log.warning("command %s did not start: %s", name, type(error).__name__)
            raise Skipped("windows_no_answer") from error
        with process:
            while True:
                try:
                    output, _ = process.communicate(
                        timeout=min(0.1, max(0, end - time.monotonic()))
                    )
                    if process.returncode:  # Normal in ping when nobody answers.
                        log.info("command %s ended with code %s", name, process.returncode)
                        if name.lower() == "powershell.exe" or (
                            name.lower() == "ping.exe" and process.returncode != 1
                        ):
                            raise Skipped("windows_no_answer")
                    if name.lower() == "ping.exe" and not output.strip():
                        raise Skipped("windows_no_answer")
                    return output.decode("ascii", "replace")
                except subprocess.TimeoutExpired:
                    if self.cancel.is_set() or time.monotonic() > end:
                        process.kill()
                        if not self.cancel.is_set():
                            log.warning("command %s stopped after %s s", name, timeout)
                        raise Skipped("too_long") from None


@dataclass(frozen=True)
class Step:
    """How to run one check.

    ``seconds`` is the usual time (for the estimate) and ``limit`` the longest wait. When a
    ``layer`` is critical, the steps after it are not tested. ``after`` may correct earlier
    results once this one is known. ``cost`` tells the technician how long it can take.
    ``level`` says if it belongs to the Advanced level, and ``mode`` which is the first with it.
    """

    name: str
    run: Callable[[Context], Check]
    seconds: float
    limit: float
    layer: bool = False
    after: Callable[[list[Check]], None] | None = None
    cost: str = "fast"  # fast, medium or slow
    level: str = "basic"
    mode: str = "quick"
