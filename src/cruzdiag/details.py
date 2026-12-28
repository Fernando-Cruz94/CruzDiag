"""What a report has besides the result of each check: the evidence that a diagnosis needs.

Everything here can be read in the report before it is shared. It has the apps that failed and
the source, number and amount of the errors of Windows, but never their text. The names that say
what the person has or uses without helping (other apps, devices, updates) are left out.
"""

import json
import re

from cruzdiag import __version__, space, windows
from cruzdiag.crash import ADDRESSES, HIDDEN, PRIVATE
from cruzdiag.identity import Identity
from cruzdiag.scan import ScanResult

FORMAT = 2  # Goes up when an older CruzDiag could not understand the file.
DATA_ID = "cruzdiag-data"  # The part of the report that CruzDiag reads.
MOST = 10  # Lines of each list.
LONGEST = 200  # Letters of a name. ``received.py`` rejects a longer one.
# Name in the report, the fact that a scan keeps and the list inside it.
LISTS = {
    "closings": ("closings", "programs"),
    "services": ("services", "problems"),
    "devices": ("devices", "devices"),
    "events": ("events", "others"),
    "reports": ("kernel", "reports"),
    "updates": ("update_failures", "failed"),
    "cards": ("graphics", "cards"),
    "bios": ("bios", "version"),
    "space": ("space", "places"),
}
CLOSED = ("space", "when")  # Only words of CruzDiag itself, so there is no name to remove.
STATES = {"services": 1}  # The column that is a word of CruzDiag, not a name.
VERSIONS = {"cards": 1, "bios": 1}  # The column that may look like an address.
UPDATE = re.compile(r"KB\d{6,8}", re.I)
SHORT = 4  # A name with fewer letters may be part of any word.
GENERIC = {"desktop", "laptop", "notebook", "windows", "home", "office", "user", "admin"}


def names_of(who: Identity) -> set[str]:
    """The names of a PC and its user, and the parts that say who it is."""
    parts = {part for name in (who.pc, who.user) for part in re.split(r"[\W_]+", name)}
    useful = {p for p in parts if len(p) > 2 and not p.isdigit() and p.casefold() not in GENERIC}
    return {who.pc.strip(), who.user.strip()} - {""} | useful


def scrub(text: str, names: set[str], patterns: tuple[re.Pattern, ...] = PRIVATE) -> str:
    """Remove the names and anything that looks like an address, a mail or a password."""
    for pattern in patterns:
        text = pattern.sub(HIDDEN, text)
    for name in sorted(names, key=len, reverse=True):
        found = re.escape(name)
        if len(name) < SHORT:
            found = rf"(?<![^\W\d_]){found}(?![^\W\d_])"
        text = re.sub(found, HIDDEN, text, flags=re.I)
    return text


def clean(details: dict, names: set[str], patterns: tuple[re.Pattern, ...] = PRIVATE) -> dict:
    """The lists without what is private. The words that CruzDiag looks up later stay."""

    def cell(key: str, column: int, value: str | int) -> str | int:
        if not isinstance(value, str) or STATES.get(key) == column:
            return value
        return scrub(value, names, () if VERSIONS.get(key) == column else patterns)

    return {
        key: rows
        if key in CLOSED
        else [[cell(key, column, value) for column, value in enumerate(row)] for row in rows]
        for key, rows in details.items()
    }


def _short(value: object) -> object:
    """A name that the technician edition can open. The last sign says that it was cut."""
    if isinstance(value, str) and len(value) > LONGEST:
        return value[: LONGEST - 1] + "…"
    return value


def fit(details: dict) -> dict:
    """The lists with no name longer than what can be opened."""
    return {
        key: rows if key in CLOSED else [[_short(value) for value in row] for row in rows]
        for key, rows in details.items()
    }


def collect(facts: dict, names: set[str] | None = None) -> dict:
    """Lists that a scan already read. ``names`` are the ones that must not appear.

    An address or a mail never appears, even if the names do.
    """
    found = {
        key: [list(row) for row in windows.known(facts, *place)[:MOST]]
        for key, place in LISTS.items()
    }
    # The name of a device may say who owns it. Its code and its model are enough.
    found["devices"] = [["", code, model] for _, code, model in found["devices"]]
    # The name of an update may say which apps the person has.
    found["updates"] = [
        [number[0].upper() if (number := UPDATE.search(name)) else "", count]
        for name, count in found["updates"]
    ]
    found = clean(found, names or set(), PRIVATE if names else ADDRESSES)
    when = facts.get("events")
    dates = when.get("when", {}) if isinstance(when, dict) else {}
    found["when"] = {kind: list(days) for kind, days in dates.items()}
    return found


def to_facts(details: dict) -> dict:
    """The opposite of ``collect``: what the screens and the causes read after a scan."""
    facts: dict = {}
    for key, (fact, place) in LISTS.items():
        facts.setdefault(fact, {})[place] = [tuple(row) for row in details[key]]
    facts["events"]["when"] = {kind: tuple(days) for kind, days in details["when"].items()}
    return facts


def places(facts: dict) -> list[dict]:
    """What takes up space, as lines of a list. Each one says its group."""
    lines = []
    for group, name, size in space.rows(facts):
        unit, values = space.amount(size)
        data = f"details.{group}_{unit}"
        lines.append({"name": "", "label": f"space.{name}", "data": data, "values": values})
    return lines


def sections(details: dict) -> list[dict]:
    """Lists to show. ``name`` is a name of Windows, and ``label`` and ``data`` are text keys."""

    def row(name: str, data: str, label: str = "", /, **values: int | str) -> dict:
        return {"name": name, "label": label, "data": f"details.{data}", "values": values}

    def device(code: int, model: str) -> dict:
        return row(model, "code", "" if model else "details.no_model", n=code)

    found = {
        "when": [
            row("", "dates", f"details.{kind}", first=first, last=last)
            for kind, (first, last) in details["when"].items()
        ],
        "closings": [row(name, "times", n=n) for name, n in details["closings"]],
        "services": [row(name, state) for name, state in details["services"]],
        "devices": [device(code, model) for _, code, model in details["devices"]],
        "events": [row(name, "times", n=n) for name, n in details["events"]],
        "reports": [row(name, "times", n=n) for name, n in details["reports"]],
        "updates": [
            row(name, "times", "" if name else "details.no_number", n=n)
            for name, n in details["updates"]
        ],
        "cards": [
            row(name, "is", "" if name else "check.graphics", name=version)
            for name, version in details["cards"]
        ],
        "bios": [
            row(name, "is", "" if name else "check.bios", name=version)
            for name, version in details["bios"]
        ],
        "space": places(to_facts(details)),
    }
    return [{"title": f"details.{key}", "rows": rows} for key, rows in found.items() if rows]


def lines(details: dict, texts: dict[str, str]) -> list[tuple[str, list[tuple[str, str]]]]:
    """The same lists as text: title, and the name and the data of each line."""
    return [
        (
            texts[section["title"]],
            [
                (r["name"] or texts[r["label"]], texts[r["data"]].format(**r["values"]))
                for r in section["rows"]
            ],
        )
        for section in sections(details)
    ]


def payload(result: ScanResult, who: Identity, details: dict) -> dict:
    """What CruzDiag needs to open the report on another PC. All of it is also shown there."""
    return {
        "format": FORMAT,
        "cruzdiag": __version__,
        "symptom": result.symptom,
        "mode": result.mode,
        "finished": result.finished_at.isoformat(timespec="seconds"),
        "steps": list(result.steps) or [check.name for check in result.checks],
        "checks": [
            {"name": c.name, "data": c.data, "status": c.status, "values": c.values}
            for c in result.checks
        ],
        "problems": [
            # The trace only has names of code, so the report is enough to find the error.
            {"code": p.code, "kind": p.kind, "step": p.step, "cause": p.cause}
            | ({"trace": list(p.trace)} if p.trace else {})
            for p in result.problems
        ],
        "identity": {
            "pc": _short(who.pc),
            "user": _short(who.user),
            "model": _short(who.model),
            "board": who.board,
            "hidden": who.hidden,
        },
        "details": details,
    }


def as_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)
