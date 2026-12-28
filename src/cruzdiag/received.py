"""Opens a report that came from another PC. Technician only.

The file comes from outside, so nothing in it is trusted: it has a maximum size, only one part of
it is read, each value is checked against what CruzDiag itself writes, and nothing in it is ever
run or opened. Every text on screen comes from the catalogs of this program, except the names,
which are short and are shown as plain text.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

from cruzdiag import cause, details, events, explain, i18n, space
from cruzdiag.crash import MAX_TRACE, Problem, clean_trace, log
from cruzdiag.identity import Identity
from cruzdiag.last_report import HEADINGS
from cruzdiag.model import MODES, Check
from cruzdiag.scan import PLANS, ScanResult

LARGEST = 2 * 1024 * 1024  # Bytes. A real report has less than 100 KB.
MOST_CHECKS = 100
BIGGEST = 10**9
STATES = {"services": ("stopped", "disabled")}
# What each list has, in order.
ROWS = {
    "closings": (str, int),
    "services": (str, str),
    "devices": (str, int, str),
    "events": (str, int),
    "reports": (str, int),
    "updates": (str, int),
    "cards": (str, str),
    "bios": (str, str),
    "space": (str, int),
}
NEWER = {"space"}  # The reports before 0.11 do not have them.


class NotAReport(Exception):
    """``key`` is the text that explains it."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


@dataclass
class Received:
    """A scan of another PC. The screens use it like a scan that has just ended here."""

    result: ScanResult
    facts: dict
    who: Identity
    version: str
    events: list = field(default_factory=list)  # The times of each check are not in a report.

    def progress(self) -> dict:
        return {
            "running": False,
            "done": len(self.result.checks),
            "total": self.result.total,
            "current": "",
            "part": 0,
            "seconds_left": 0,
        }

    def cancel(self) -> None:
        """It has already ended."""


class _Finder(HTMLParser):
    """Text of the element with the data. The rest of the page is ignored."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.inside = False
        self.found: list[str] = []
        self.times = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "pre" and ("id", details.DATA_ID) in attrs:
            self.inside = True
            self.times += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "pre":
            self.inside = False

    def handle_data(self, data: str) -> None:
        if self.inside:
            self.found.append(data)


def read(path: Path) -> Received:
    """The scan inside a report. Raises OSError, or NotAReport if the file is something else."""
    with path.open("rb") as file:
        raw = file.read(LARGEST + 1)
    if len(raw) > LARGEST:
        raise NotAReport("received.too_big")
    try:
        finder = _Finder()
        finder.feed(raw.decode("utf-8"))
        finder.close()
        if finder.times != 1:
            raise NotAReport("received.not_a_report")
        return _understand(json.loads("".join(finder.found)))
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, IndexError) as error:
        # Only the kind of error: the file may have names.
        log.warning("report not understood: %s", type(error).__name__)
        raise NotAReport("received.damaged") from error


def _understand(data: dict) -> Received:
    if type(data["format"]) is not int or data["format"] < 1:
        raise ValueError("Invalid format")
    if data["format"] > details.FORMAT:
        raise NotAReport("received.newer")
    texts = i18n.load("en", technician=True)
    if data["symptom"] not in (*PLANS, *HEADINGS) or data["mode"] not in MODES:
        raise ValueError("Unknown scan")
    if not re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", data["cruzdiag"]):
        raise ValueError("Invalid version")
    steps = _some(data["steps"], MOST_CHECKS)
    if len(set(steps)) != len(steps) or any(f"check.{name}" not in texts for name in steps):
        raise ValueError("Unknown check")
    checks = [_check(row, texts) for row in _some(data["checks"], MOST_CHECKS)]
    # The checks that ended are always the first ones.
    if not steps or [check.name for check in checks] != steps[: len(checks)]:
        raise ValueError("The checks are not in order")
    finished = datetime.fromisoformat(data["finished"])
    if finished.tzinfo or not 2020 <= finished.year <= 2100:
        raise ValueError("Invalid date")
    result = ScanResult(data["symptom"], len(steps), checks, finished, mode=data["mode"])
    result.steps = tuple(steps)
    result.problems = [
        _problem(row, texts, data["cruzdiag"]) for row in _some(data["problems"], MOST_CHECKS)
    ]
    facts = details.to_facts(_details(data["details"]))
    # If a mix of values cannot be explained, CruzDiag did not write it.
    causes = cause.causes(result, events.when(facts))
    explain.conclude(result, causes)
    explain.care(result)
    return Received(result, facts, _identity(data["identity"]), data["cruzdiag"])


def _some(rows: object, most: int) -> list:
    if not isinstance(rows, list) or len(rows) > most:
        raise ValueError("Invalid list")
    return rows


def _name(value: object, longest: int = details.LONGEST) -> str:
    """A name without signs that cannot be seen, which could change what is on screen."""
    if not isinstance(value, str) or len(value) > longest:
        raise ValueError("Invalid name")
    return "".join(letter for letter in value if letter.isprintable()).strip()


def _number(value: object) -> int:
    if type(value) is not int or not 0 <= value <= BIGGEST:
        raise ValueError("Invalid number")
    return value


def _check(row: dict, texts: dict[str, str]) -> Check:
    values = dict(row["values"])
    for key, value in values.items():
        if not re.fullmatch(r"[a-z][a-z_]{0,29}", key):
            raise ValueError("Invalid value")
        if key != "drive":
            _number(value)
    # ``Check`` looks at the status and the letter of the drive. This looks at the texts.
    check = Check(row["name"], row["data"], row["status"], values)
    texts[f"data.{check.data}"].format(**values)
    return check


def _problem(row: dict, texts: dict[str, str], version: str) -> Problem:
    code, kind, step, why = (row[key] for key in ("code", "kind", "step", "cause"))
    if not re.fullmatch(r"[0-9A-F]{8}", code) or not re.fullmatch(r"[A-Za-z_]\w{0,59}", kind):
        raise ValueError("Invalid error")
    if (step != "scan" and f"check.{step}" not in texts) or f"cause.{why}" not in texts:
        raise ValueError("Unknown error")
    trace = clean_trace(_some(row.get("trace", []), MAX_TRACE))  # Before 0.10.2 there was none.
    return Problem(code, kind, step, "", "", why, version, "", "", "", trace=trace)


def _identity(row: dict) -> Identity:
    pc, user, model = (_name(row[key]) for key in ("pc", "user", "model"))
    if type(row["board"]) is not bool or type(row["hidden"]) is not bool:
        raise ValueError("Invalid identity")
    if row["hidden"]:
        pc = user = ""
    return Identity(pc, user, model, row["board"], row["hidden"])


def _details(data: dict) -> dict:
    found: dict = {}
    for key, kinds in ROWS.items():
        found[key] = []
        for row in _some(data.get(key, []) if key in NEWER else data[key], details.MOST):
            if len(row) != len(kinds):
                raise ValueError("Invalid line")
            pairs = zip(row, kinds, strict=True)
            found[key].append([_name(v) if kind is str else _number(v) for v, kind in pairs])
            if key in STATES and row[-1] not in STATES[key]:
                raise ValueError("Unknown state")
            if key == "space" and row[0] not in space.GROUP_OF:
                raise ValueError("Unknown place")
    found["when"] = {}
    for kind, days in data["when"].items():
        first, last = map(_number, days)
        if kind not in events.KINDS or last > first:
            raise ValueError("Invalid dates")
        found["when"][kind] = [first, last]
    return found
