"""Crash reports of CruzDiag itself: one file per fingerprint, on this PC only.

``logs/`` keeps a short record of each scan and ``crashes/`` one JSON file per error. Nothing
here is ever sent.
"""

import contextlib
import errno
import faulthandler
import hashlib
import json
import logging
import os
import re
import socket
import sys
import threading
import traceback
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platformdirs import user_data_path

from cruzdiag import __version__, storage

MAX_REPORTS = 20
MAX_MESSAGE = 500
MAX_TRACE = 16  # Lines of code of each error: the last ones, closest to it.
LOG_LINES = 60  # The end of the log, in the file with every report.
REPORT_NAME = re.compile(r"crash-[0-9A-F]{8}\.json")
CODE_LINE = re.compile(r"[\w.-]+\.(?:py|js):\d+(?: [\w.$<>]{1,80})?")  # File, line and function.
CAUSES = ("unexpected", "permission", "missing", "memory", "disk_full", "closed")
HIDDEN = "[hidden]"
ADDRESSES = (
    re.compile(r"(?:https?|file)://[^\s'\"<>]+", re.I),
    re.compile(r"(?<=[\\/]Users[\\/])[^\\/'\"]+", re.I),
    re.compile(r"(?<=[\\/]Users\\\\)[^\\/'\"]+", re.I),  # Paths inside quotes: C:\\Users\\name
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    # IPv6, MAC and IPv4. A low line may join them to a name, as in "app_192.0.2.1.exe".
    re.compile(r"(?<![^\W_])(?<!:)(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![^\W_]|:)", re.I),
    re.compile(r"(?<![^\W_])(?:[0-9a-f]{2}-){5}[0-9a-f]{2}(?![^\W_])", re.I),
    re.compile(r"(?<![^\W_])(?<!\.)(?:\d{1,3}\.){3}\d{1,3}(?![^\W_])"),
)
SECRET = re.compile(
    r"\b(?:authorization|bearer|token|api[_-]?key|password|passwd|secret)\b"
    r"[\"']?\s*[:= ]\s*.+",
    re.I,
)
PRIVATE = (SECRET, *ADDRESSES)

log = logging.getLogger("cruzdiag")


@dataclass
class Problem:
    """One error of the program. ``step`` is a check name, or a key of ``where``.

    ``trace`` has only names of code: file, line and function. The last line is where it failed.
    """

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
    screen: str = ""  # The screen of the window that was open.
    trace: Sequence[str] = ()
    write_error: str = ""  # Why the report could not be written; empty when it was.


def default_folder() -> Path:
    return user_data_path("CruzDiag", appauthor=False)


def fingerprint(kind: str, step: str, version: str, place: str = "") -> str:
    """With the place, two different errors of one screen never share a report."""
    return hashlib.sha256(f"{kind}|{step}|{version}|{place}".encode()).hexdigest()[:8].upper()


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
    own = [frame for frame in frames if package in Path(frame.filename).parents]
    frame = (own or frames)[-1]
    return f"{Path(frame.filename).name}:{frame.lineno}"


def _lines(error: BaseException) -> list[str]:
    return [
        f"{Path(frame.filename).name}:{frame.lineno} {frame.name}"
        for frame in traceback.extract_tb(error.__traceback__)
    ]


def trace_of(error: BaseException) -> list[str]:
    """Where the error passed, without folders or values. An earlier error that led to it goes
    first."""
    before = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
    return (_lines(before)[-MAX_TRACE // 2 :] if before else []) + _lines(error)


def clean_trace(lines: Sequence[object]) -> list[str]:
    """Only names of code. Anything else is left out, wherever it came from."""
    good = [line for line in lines if isinstance(line, str) and CODE_LINE.fullmatch(line)]
    return good[-MAX_TRACE:]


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
        kind, place = type(error).__name__, place_of(error)
        return self.add(kind, step, message, place, cause_of(error), trace_of(error))

    def add(
        self,
        kind: str,
        step: str,
        message: str,
        place: str = "",
        cause: str = "unexpected",
        trace: Sequence[str] = (),
        screen: str = "",
        version: str = __version__,
    ) -> Problem:
        now = datetime.now().isoformat(sep=" ", timespec="seconds")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,59}", kind) or hide(kind) != kind:
            kind = "Error"
        if not re.fullmatch(r"[\w-]+\.(?:js|py):\d+", place) or hide(place) != place:
            place = ""
        code = fingerprint(kind, step, version, place)
        problem = Problem(
            *(code, kind, step, place, hide(message), cause, version, system(), now, now),
            screen=screen if re.fullmatch(r"\w{1,30}", screen) else "",
            trace=clean_trace(trace),
        )
        log.error("crash %s: %s in %s, %s", code, kind, step, place or "unknown place")
        self._save(problem)
        return problem

    def seen_in(self, problem: Problem, screen: str) -> None:
        """Python wrote this report before the window could say which screen was open."""
        if re.fullmatch(r"\w{1,30}", screen):
            problem.screen = screen
            self._save(problem, again=False)

    def all(self) -> list[Problem]:
        """The reports of this PC, the newest first. A damaged one is left out."""
        found = []
        with contextlib.suppress(OSError):
            for path in self.folder.iterdir():
                if REPORT_NAME.fullmatch(path.name):
                    with contextlib.suppress(OSError, ValueError, TypeError, RecursionError):
                        found.append(_read(path.read_text("utf-8")))
        return sorted(found, key=lambda problem: problem.last, reverse=True)

    def _save(self, problem: Problem, again: bool = True) -> None:
        with self._lock:
            if not self._write_error:
                try:
                    with storage.locked(self.folder, "crashes"):
                        self._write(problem, again)
                except Exception as failure:  # Reporting this one would start a loop.
                    self._write_error = hide(reason(failure))
            problem.write_error = self._write_error

    def _write(self, problem: Problem, again: bool) -> None:
        path = self.folder / f"crash-{problem.code}.json"
        try:
            earlier = json.loads(path.read_text("utf-8"))
            first, count = datetime.fromisoformat(earlier["first"]), earlier["count"]
            if type(count) is int and count > 0:
                problem.first, problem.count = (
                    first.isoformat(sep=" ", timespec="seconds"),
                    count + again,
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


def _read(text: str) -> Problem:
    """A report may come from an earlier version, or someone may have changed it."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise TypeError("Expected a report")
    known = {field.name for field in fields(Problem)} - {"write_error"}
    problem = Problem(**{name: value for name, value in data.items() if name in known})
    if type(problem.count) is not int or not isinstance(problem.trace, (list, tuple)):
        raise TypeError("Invalid report")
    for name in known - {"count", "trace"}:
        value = getattr(problem, name)
        if not isinstance(value, str) or len(value) > MAX_MESSAGE:
            raise TypeError("Invalid report")
    for name in ("first", "last"):
        datetime.fromisoformat(getattr(problem, name))
    problem.trace = clean_trace(problem.trace)
    if problem.cause not in CAUSES:
        problem.cause = "unexpected"
    return problem


def watch_threads(crashes: CrashLog) -> None:
    """An error in a thread of its own has nobody to see it, so it is written down here."""

    def failed(args: threading.ExceptHookArgs) -> None:
        if isinstance(args.exc_value, Exception):
            crashes.record(args.exc_value, "background")

    threading.excepthook = failed


_open: "Session | None" = None  # The one of this window, if there is a window.


def doing(step: str) -> None:
    """The check that starts, or nothing when the scan ends."""
    if _open:
        _open.doing(step)


class Session:
    """A small file that only exists while the window is open.

    If CruzDiag ends without closing it, the next one finds it there and writes the report. It
    has the version, the checks that started and, when Python can say it, where the code was.
    """

    def __init__(self, folder: Path) -> None:
        self.path = folder / "crashes" / f"open-{os.getpid()}-{os.urandom(4).hex()}.txt"
        global _open
        self._file, _open = None, self
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._file = open(self.path, "w", encoding="utf-8")
            self._file.write(f"version {__version__}\n")
            self._file.flush()
            faulthandler.enable(self._file)
        except (OSError, RuntimeError):  # Optional: the program works without it.
            self.end()

    def doing(self, step: str) -> None:
        with contextlib.suppress(OSError, ValueError):  # ValueError: it has just been closed.
            if self._file:
                self._file.write(f"doing {step}\n")
                self._file.flush()

    def end(self) -> None:
        """The window closed well, or Windows is shutting down."""
        global _open
        if _open is self:
            _open = None
        if self._file:
            faulthandler.disable()
            with contextlib.suppress(OSError):
                self._file.close()
            self._file = None
        with contextlib.suppress(OSError):
            self.path.unlink(missing_ok=True)


def find_closed(crashes: CrashLog) -> int:
    """Write a report of each window that ended without closing. It gives how many there were."""
    found = 0
    with contextlib.suppress(OSError):
        for path in list(crashes.folder.glob("open-*.txt")):
            with contextlib.suppress(OSError):
                with open(path, encoding="utf-8", errors="replace") as file:
                    text = file.read(200_000)
                path.unlink()  # Windows refuses while the other window is still open.
                _was_closed(crashes, text)
                found += 1
    return found


def _was_closed(crashes: CrashLog, text: str) -> None:
    version = re.search(r"^version ([\w.]{1,20})$", text, re.M)
    steps = re.findall(r"^doing (\w{0,40})$", text, re.M)
    # What Python wrote last. The most recent call goes first there, and last in a report.
    fatal = re.split(r"^(?:Windows fatal exception|Fatal Python error): ", text, flags=re.M)
    fatal = fatal[-1] if len(fatal) > 1 else ""
    message = fatal.partition("\n")[0].strip()
    own = next((part for part in fatal.split("\n\n") if "Current thread" in part), fatal)
    calls = re.findall(r'File "(?:[^"\n]*[\\/])?([^"\\/\n]+)", line (\d+) in ([\w<>]+)', own)
    trace = [f"{file}:{line} {name}" for file, line, name in reversed(calls)]
    crashes.add(
        "AbruptClose",
        (steps[-1] if steps else "") or "window",
        message,
        trace[-1].partition(" ")[0] if trace else "",
        "closed",
        trace,
        version=version[1] if version else __version__,
    )


def log_end(folder: Path) -> list[str]:
    """Last lines of the log, which tell what CruzDiag was doing."""
    try:
        text = (folder / "logs" / "cruzdiag.log").read_text("utf-8", "replace")
    except OSError:
        return []
    return [hide(line) for line in text.splitlines()[-LOG_LINES:]]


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
            ("failure.screen", problem.screen),
            ("settings.version", f"CruzDiag {problem.version}, {problem.system}"),
            ("failure.first", problem.first),
            ("failure.last", problem.last),
            ("failure.count", problem.count),
        )
        lines = [f"{texts[key]}: {value}" for key, value in rows if value]
        if problem.trace:
            lines += [f"{texts['failure.trace']}:", *(f"  {line}" for line in problem.trace)]
        parts.append("\n".join(lines))
    return "\n\n".join(parts) + "\n"


def step_text(step: str, texts: dict[str, str]) -> str:
    # The device sheet has its own parts, only in the texts of the technician.
    found = (texts.get(f"{section}.{step}") for section in ("check", "device", "where"))
    # The two editions share the folder, and the client one has no texts for the other's checks.
    return next((text for text in found if text), step)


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
