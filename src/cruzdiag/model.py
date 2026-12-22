"""Pieces shared by the scan engine and the checks."""

import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from cruzdiag.crash import log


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
        if any(isinstance(value, str) and len(value) != 1 for value in self.values.values()):
            raise ValueError("A check can only hold counts and drive letters")


class Skipped(Exception):
    """A check could not be done. ``reason`` is a ``data.*`` key."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Context:
    """What the checks of one scan share."""

    def __init__(self) -> None:
        self.cancel = threading.Event()
        self.facts: dict = {}

    def run(self, command: list[str], timeout: float) -> str:
        """Run a read-only system command; it is stopped on cancel or when time runs out."""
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
                    output, _ = process.communicate(timeout=0.1)
                    if process.returncode:  # Normal in ping when nobody answers.
                        log.info("command %s ended with code %s", name, process.returncode)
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
    results once this one is known.
    """

    name: str
    run: Callable[[Context], Check]
    seconds: float
    limit: float
    layer: bool = False
    after: Callable[[list[Check]], None] | None = None
