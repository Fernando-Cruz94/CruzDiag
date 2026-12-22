"""Pieces shared by the scan engine and the checks."""

import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Check:
    """Result of one check.

    ``name`` and ``data`` are catalog keys (``check.*`` and ``data.*``). ``values`` fills the
    data text and only holds counts, so a report can never leak an address or a name.
    """

    name: str
    data: str
    status: str  # ok, warning, critical, skipped or not_tested
    values: dict[str, int] = field(default_factory=dict)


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
        end = time.monotonic() + timeout
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            raise Skipped("windows_no_answer") from error
        with process:
            while True:
                try:
                    output, _ = process.communicate(timeout=0.1)
                    return output.decode("ascii", "replace")
                except subprocess.TimeoutExpired:
                    if self.cancel.is_set() or time.monotonic() > end:
                        process.kill()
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
