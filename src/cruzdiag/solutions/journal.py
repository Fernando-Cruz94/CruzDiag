"""History of the solutions: one line for each thing that happened, and none is ever changed.

What is going to be done reaches the disk before Windows is touched. If the power goes in the
middle, a line that started and never ended says what was left half done, and how it was before.
It stays on this PC: it has names of programs and DNS servers.
"""

import json
import os
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import psutil

from cruzdiag import __version__
from cruzdiag.crash import log
from cruzdiag.solutions.changes import Change, describe

NAME = "history.jsonl"
# How an operation can end. Only the first two are good news.
SOLVED, UNDONE = "solved", "undone"
NOT_SOLVED = "not_solved"  # The change was made and the check still finds the problem.
UNSURE = "unsure"  # The change was made and the check could not be repeated.
FAILED = "failed"  # Windows did not allow it.
PARTLY = "partly"  # Someone changed it again after the solution, so it was not touched.
KEPT = "kept"  # It was left half done, and the technician chose to leave it like that.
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
    owner: tuple[int, float] = (0, 0.0)  # Process that did it, and when that process started.

    @property
    def root(self) -> str:
        return self.of or self.id


@dataclass
class Entry:
    """A solution and what happened with it afterwards."""

    first: Operation
    last: Operation = field(init=False)

    def __post_init__(self) -> None:
        self.last = self.first


def _me() -> tuple[int, float]:
    return os.getpid(), psutil.Process().create_time()


def _alive(owner: tuple[int, float]) -> bool:
    """Windows gives the same number to another program later, so the start counts too."""
    try:
        return abs(psutil.Process(owner[0]).create_time() - owner[1]) < 1
    except (psutil.Error, ValueError):
        return False


class Journal:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "solutions" / NAME

    def _add(self, line: dict) -> None:
        """Write a line and wait until it is on the disk. Raises OSError."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+b") as file:
            text = json.dumps(line).encode("ascii") + b"\n"
            if file.seek(0, os.SEEK_END):
                file.seek(-1, os.SEEK_END)
                if file.read(1) != b"\n":  # The power went while the last one was written.
                    text = b"\n" + text
            file.write(text)
            file.flush()
            os.fsync(file.fileno())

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

    def end(self, number: str, outcome: str) -> None:
        at = f"{datetime.now():%Y-%m-%dT%H:%M:%S}"
        self._add({"event": "ended", "id": number, "at": at, "outcome": outcome})

    def entries(self) -> list[Entry]:
        """The newest first. A line that cannot be understood is left out. Raises OSError."""
        try:
            lines = self.path.read_bytes().splitlines()
        except FileNotFoundError:
            return []
        found: dict[str, Operation] = {}
        for line in lines:
            try:
                raw = json.loads(line)
                if raw["event"] == "started":
                    operation = _operation(raw)
                    found[operation.id] = operation
                elif raw["event"] == "ended" and raw["outcome"] in ENDS:
                    found[raw["id"]].outcome = raw["outcome"]
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
                log.warning("history: a line was not understood: %s", type(error).__name__)
        entries: dict[str, Entry] = {}
        for operation in found.values():
            if operation.outcome == UNFINISHED and _alive(operation.owner):
                operation.outcome = RUNNING
            if not operation.of:
                entries[operation.id] = Entry(operation)
            elif operation.of in entries:
                entries[operation.of].last = operation
        return list(entries.values())[::-1]


def _operation(raw: dict) -> Operation:
    """What the file says. Its changes are checked again before one is undone."""
    changes = [Change(**change) for change in raw["changes"]]
    process, born = raw["owner"]
    texts = [raw["id"], raw["fix"], raw["of"]]
    texts += [text for change in changes for text in (change.kind, change.target, change.shown)]
    if not all(isinstance(text, str) for text in texts) or type(process) is not int:
        raise ValueError("Invalid line")
    for change in changes:  # A value that the screen could not show.
        describe(change)
    at = datetime.fromisoformat(raw["at"])
    return Operation(raw["id"], raw["fix"], at, changes, raw["of"], owner=(process, float(born)))
