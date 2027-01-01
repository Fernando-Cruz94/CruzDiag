"""History of the solutions: one line for each thing that happened, and none is ever changed.

What is going to be done reaches the disk before Windows is touched. If the power goes in the
middle, a line that started and never ended says what was left half done, and how it was before.
It stays on this PC: it has names of programs and DNS servers.
"""

import json
import os
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import psutil

from cruzdiag import __version__
from cruzdiag.crash import log
from cruzdiag.solutions.changes import Change, describe, undoable

NAME = "history.jsonl"
# How an operation can end. Only the first two are good news.
SOLVED, UNDONE = "solved", "undone"
NOT_SOLVED = "not_solved"  # The change was made and the check still finds the problem.
UNSURE = "unsure"  # The change was made and the check could not be repeated.
FAILED = "failed"  # Windows did not allow it.
PARTLY = "partly"  # Someone changed it again after the solution, so it was not touched.
KEPT = "kept"  # It was left half done, and the technician chose to leave it like that.
# What reading a line that someone damaged can raise.
WRONG = (ValueError, LookupError, TypeError, AttributeError, ArithmeticError, RecursionError)
ENDS = {SOLVED, UNDONE, NOT_SOLVED, UNSURE, FAILED, PARTLY, KEPT}
# It has not ended. In the first one, nobody is doing it any more.
UNFINISHED, RUNNING = "unfinished", "running"


@dataclass
class Operation:
    """One solution, or one undo of the solution ``of``."""

    id: str
    fix: str
    at: datetime
    changes: list[Change]
    of: str = ""
    outcome: str = UNFINISHED
    made: list[int] | None = None  # Positions of the changes that were made. None if unknown.
    recovered: int | None = None  # MB, when it was a cleaning.
    owner: tuple[int, float] = (0, 0.0)  # Process that did it, and when that process started.

    @property
    def root(self) -> str:
        return self.of or self.id

    @property
    def to_undo(self) -> list[Change]:
        """What was made, and the one that failed, because Windows may have made it later."""
        if self.made is None:
            return self.changes
        failed = len(self.made) if self.outcome == FAILED else -1
        return [c for n, c in enumerate(self.changes) if n in self.made or n == failed]


@dataclass
class Entry:
    """A solution and what happened with it afterwards."""

    first: Operation
    last: Operation = field(init=False)
    restored: set[tuple[str, str]] = field(default_factory=set)  # By an undo that did not end.
    replaced: bool = False  # A newer solution, still in place, changed the same thing.

    def __post_init__(self) -> None:
        self.last = self.first

    @property
    def left(self) -> list[Change]:
        """What is still to be undone. What came back is not ours any more."""
        return [c for c in self.first.to_undo if (c.kind, c.target) not in self.restored]


def _me() -> tuple[int, float]:
    return os.getpid(), psutil.Process().create_time()


def _alive(owner: tuple[int, float]) -> bool:
    """Windows gives the same number to another program later, so the start counts too."""
    try:
        return abs(psutil.Process(owner[0]).create_time() - owner[1]) < 1
    except (psutil.Error, ValueError, OverflowError):
        return False


class Journal:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "solutions" / NAME
        self._held: list[bytes] = []  # Lines that could not be written yet.

    def _add(self, line: dict) -> None:
        """Write a line and wait until it is on the disk. Raises OSError."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+b") as file:
            text = b"".join([*self._held, _text(line)])
            if file.seek(0, os.SEEK_END):
                file.seek(-1, os.SEEK_END)
                if file.read(1) != b"\n":  # The power went while the last one was written.
                    text = b"\n" + text
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        self._held.clear()

    def start(self, fix: str, changes: Sequence[Change], of: str = "") -> str:
        number = os.urandom(6).hex()
        self._add(
            {
                "event": "started",
                "id": number,
                "at": f"{datetime.now():%Y-%m-%dT%H:%M:%S}",
                "version": __version__,
                "fix": fix,
                "of": of,
                "owner": _me(),
                "changes": [asdict(change) for change in changes],
            }
        )
        return number

    def end(
        self,
        number: str,
        outcome: str,
        made: list[int] | None = None,
        recovered: int | None = None,
    ) -> None:
        self._add(_ended(number, outcome, made, recovered))

    def hold(
        self, number: str, outcome: str, made: list[int], recovered: int | None = None
    ) -> None:
        """It ended and could not be written. This CruzDiag knows it, and tries again later."""
        self._held.append(_text(_ended(number, outcome, made, recovered)))

    def entries(self) -> list[Entry]:
        """The newest first. A line that cannot be understood is left out. Raises OSError."""
        try:
            lines = self.path.read_bytes().splitlines()
        except FileNotFoundError:
            return []
        found: dict[str, Operation] = {}
        for line in [*lines, *self._held]:
            try:
                raw = json.loads(line)
                if raw["event"] == "started":
                    operation = _operation(raw)
                    found[operation.id] = operation
                elif raw["event"] == "ended" and raw["outcome"] in ENDS:
                    operation = found[raw["id"]]
                    recovered = raw.get("recovered")
                    if recovered is not None and (type(recovered) is not int or recovered < 0):
                        raise ValueError("Invalid line")
                    operation.recovered = recovered
                    operation.made = _made(raw.get("made"), len(operation.changes))
                    operation.outcome = raw["outcome"]
            except WRONG as error:
                log.warning("history: a line was not understood: %s", type(error).__name__)
        entries: dict[str, Entry] = {}
        for operation in found.values():
            if operation.outcome == UNFINISHED and _alive(operation.owner):
                operation.outcome = RUNNING
            if not operation.of:
                entries[operation.id] = Entry(operation)
            elif operation.of in entries:
                entry = entries[operation.of]
                entry.last = operation
                back = [operation.changes[n] for n in operation.made or ()]
                entry.restored |= {(change.kind, change.target) for change in back}
        newest = list(entries.values())[::-1]
        taken: set[tuple[str, str]] = set()
        for entry in newest:
            touched = {(c.kind, c.target) for c in entry.left if undoable(c)}
            entry.replaced = bool(touched & taken)
            if entry.last.outcome not in (UNDONE, PARTLY):
                taken |= touched
        return newest


def _text(line: dict) -> bytes:
    return json.dumps(line).encode("ascii") + b"\n"


def _ended(number: str, outcome: str, made: list[int] | None, recovered: int | None) -> dict:
    at = f"{datetime.now():%Y-%m-%dT%H:%M:%S}"
    line = {"event": "ended", "id": number, "at": at, "outcome": outcome, "made": made}
    return line if recovered is None else line | {"recovered": recovered}


def _made(raw: object, total: int) -> list[int] | None:
    if raw is not None and not (
        isinstance(raw, list) and all(type(n) is int and 0 <= n < total for n in raw)
    ):
        raise ValueError("Invalid line")
    return raw


def _operation(raw: dict) -> Operation:
    """What the file says. Its changes are checked again before one is undone."""
    changes = [Change(**change) for change in raw["changes"]]
    json.dumps(raw["changes"], allow_nan=False)  # The window could not read it.
    process, born = raw["owner"]
    texts = [raw["id"], raw["fix"], raw["of"]]
    texts += [text for change in changes for text in (change.kind, change.target, change.shown)]
    if not all(isinstance(text, str) for text in texts) or type(process) is not int:
        raise ValueError("Invalid line")
    if not re.fullmatch("[0-9a-f]{12}", raw["id"]):
        raise ValueError("Invalid number")
    for change in changes:  # A value that the screen could not show.
        describe(change)
    at = datetime.fromisoformat(raw["at"])
    return Operation(raw["id"], raw["fix"], at, changes, raw["of"], owner=(process, float(born)))
