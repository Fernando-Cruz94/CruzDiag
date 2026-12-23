"""Crash reports of CruzDiag itself: one file per fingerprint, on this PC only.

``logs/`` keeps a short record of each scan and ``crashes/`` one JSON file per error. Nothing
here is ever sent.
"""

import contextlib
import errno
import hashlib
import json
import logging
import os
import re
import socket
import sys
import threading
import traceback
from dataclasses import asdict, dataclass
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platformdirs import user_data_path

from cruzdiag import __version__, storage

MAX_REPORTS = 20
MAX_MESSAGE = 500
REPORT_NAME = re.compile(r"crash-[0-9A-F]{8}\.json")
HIDDEN = "[hidden]"
PRIVATE = (
    re.compile(r"(?:https?|file)://[^\s'\"<>]+", re.I),
    re.compile(
        r"\b(?:authorization|bearer|token|api[_-]?key|password|passwd|secret)\b"
        r"[\"']?\s*[:= ]\s*.+",
        re.I,
    ),
    re.compile(r"(?<=[\\/]Users[\\/])[^\\/'\"]+", re.I),
    re.compile(r"(?<=[\\/]Users\\\\)[^\\/'\"]+", re.I),  # Paths inside quotes: C:\\Users\\name
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    re.compile(r"(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![\w:])", re.I),  # IPv6, MAC
    re.compile(r"(?<!\w)(?:[0-9a-f]{2}-){5}[0-9a-f]{2}(?!\w)", re.I),
    re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w)"),
)

log = logging.getLogger("cruzdiag")


@dataclass
class Problem:
    """One error of the program. ``step`` is a check name, or scan, window or start."""

    code: str
    kind: str
    step: str
    place: str
    message: str
    cause: str  # ``cause.*`` key
    version: str
    system: str
    first: str
    last: str
    count: int = 1
    write_error: str = ""  # Why the report could not be written; empty when it was.


def default_folder() -> Path:
    return user_data_path("CruzDiag", appauthor=False)


def fingerprint(kind: str, step: str, version: str) -> str:
    return hashlib.sha256(f"{kind}|{step}|{version}".encode()).hexdigest()[:8].upper()


def hide(text: str) -> str:
    """Remove the user, the PC name and network addresses."""
    for pattern in PRIVATE:
        text = pattern.sub(HIDDEN, text)
    names = {os.environ.get("USERNAME"), os.environ.get("COMPUTERNAME")}
    with contextlib.suppress(OSError):
        names.add(socket.gethostname())  # COMPUTERNAME only has 15 letters.
    with contextlib.suppress(RuntimeError, OSError):
        names.add(Path.home().name)
    for name in names - {None, ""}:
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", HIDDEN, text, flags=re.I)
    return " ".join(text.splitlines())[:MAX_MESSAGE]


def cause_of(error: Exception) -> str:
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "disk_full"
    known = {PermissionError: "permission", FileNotFoundError: "missing", MemoryError: "memory"}
    return next((cause for kind, cause in known.items() if isinstance(error, kind)), "unexpected")


def reason(error: Exception) -> str:
    """Short reason to show, in the words of Windows when it gives one."""
    return getattr(error, "strerror", None) or str(error) or type(error).__name__


def place_of(error: Exception) -> str:
    """File and line, without folders. The last CruzDiag line says more than a library line."""
    frames = traceback.extract_tb(error.__traceback__)
    if not frames:
        return ""
    # Not __file__: inside the .exe, the paths of the errors have no folder before "cruzdiag".
    package = Path(place_of.__code__.co_filename).parent
    own = [frame for frame in frames if Path(frame.filename).parent == package]
    frame = (own or frames)[-1]
    return f"{Path(frame.filename).name}:{frame.lineno}"


def system() -> str:
    build = sys.getwindowsversion().build
    return f"Windows {11 if build >= 22000 else 10} ({build})"


class CrashLog:
    """Writes the reports. After one failed write it never tries again."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder / "crashes"
        self._lock = threading.Lock()
        self._write_error = ""

    def record(self, error: Exception, step: str) -> Problem:
        try:
            message = str(error)
        except Exception:
            message = ""
        return self.add(type(error).__name__, step, message, place_of(error), cause_of(error))

    def add(
        self, kind: str, step: str, message: str, place: str = "", cause: str = "unexpected"
    ) -> Problem:
        now = datetime.now().isoformat(sep=" ", timespec="seconds")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,59}", kind) or hide(kind) != kind:
            kind = "Error"
        if not re.fullmatch(r"[\w-]+\.(?:js|py):\d+", place) or hide(place) != place:
            place = ""
        code = fingerprint(kind, step, __version__)
        problem = Problem(
            code, kind, step, place, hide(message), cause, __version__, system(), now, now
        )
        log.error("crash %s: %s in %s", code, kind, step)
        with self._lock:
            if not self._write_error:
                try:
                    with storage.locked(self.folder, "crashes"):
                        self._write(problem)
                except Exception as failure:  # Reporting this one would start a loop.
                    self._write_error = hide(reason(failure))
            problem.write_error = self._write_error
        return problem

    def _write(self, problem: Problem) -> None:
        path = self.folder / f"crash-{problem.code}.json"
        try:
            earlier = json.loads(path.read_text("utf-8"))
            first, count = datetime.fromisoformat(earlier["first"]), earlier["count"]
            if type(count) is int and count > 0:
                problem.first, problem.count = (
                    first.isoformat(sep=" ", timespec="seconds"),
                    count + 1,
                )
        except (FileNotFoundError, ValueError, KeyError, TypeError, RecursionError):
            pass  # New, or damaged: start again.
        data = asdict(problem)
        del data["write_error"]
        storage.replace(path, json.dumps(data, indent=2, ensure_ascii=False))
        with contextlib.suppress(OSError):  # The report is already written.
            self._rotate(path)

    def _rotate(self, newest: Path) -> None:
        """Delete the reports not seen for longest. Other files are never touched."""
        reports = [
            path
            for path in self.folder.iterdir()
            if REPORT_NAME.fullmatch(path.name) and path != newest
        ]
        reports.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        for path in reports[MAX_REPORTS - 1 :]:
            with contextlib.suppress(OSError):  # One file in use must not keep the others.
                path.unlink(missing_ok=True)


def as_text(problems: list[Problem], texts: dict[str, str]) -> str:
    """Plain text to copy or save."""
    parts = []
    for problem in problems:
        rows = (
            ("failure.code", problem.code),
            ("failure.what", f"{texts[f'cause.{problem.cause}']} ({problem.kind})"),
            ("failure.step", step_text(problem.step, texts)),
            ("failure.place", problem.place),
            ("failure.message", problem.message),
            ("settings.version", f"CruzDiag {problem.version}, {problem.system}"),
            ("failure.first", problem.first),
            ("failure.last", problem.last),
            ("failure.count", problem.count),
        )
        parts.append("\n".join(f"{texts[key]}: {value}" for key, value in rows if value))
    return "\n\n".join(parts) + "\n"


def step_text(step: str, texts: dict[str, str]) -> str:
    # The device sheet has its own parts, only in the texts of the technician.
    found = (texts.get(f"{section}.{step}") for section in ("check", "device", "where"))
    return next(text for text in found if text)


class _LogFile(RotatingFileHandler):
    def emit(self, record: logging.LogRecord) -> None:
        # Close between records so another open edition can rotate the file on Windows.
        try:
            with storage.locked(Path(self.baseFilename), "logs"):
                try:
                    super().emit(record)
                finally:
                    if self.stream:
                        self.stream.close()
                        self.stream = None
        except OSError:
            self.handleError(record)

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802
        """The log is optional: if it cannot be written, stop using it."""
        log.removeHandler(self)
        self.close()


def start_log(folder: Path) -> None:
    """Normal record of each scan, with no personal data. At most three small files."""
    log.setLevel(logging.INFO)
    log.propagate = False
    path = folder / "logs" / "cruzdiag.log"
    if any(
        isinstance(h, _LogFile) and Path(h.baseFilename) == path.absolute() for h in log.handlers
    ):
        return
    try:
        (folder / "logs").mkdir(parents=True, exist_ok=True)
        handler = _LogFile(
            path,
            delay=True,
            maxBytes=200_000,
            backupCount=2,
            encoding="utf-8",
        )
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
