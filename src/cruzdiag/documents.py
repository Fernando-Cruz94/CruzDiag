"""The documents that the technician makes from a scan, of this PC or of a report that arrived.

Technician only. Each document is a list of blocks, and the same blocks become HTML or Markdown,
so both formats always say the same. The one for an AI has no names: pasting it there is sharing
it. Nothing here is sent.
"""

import json
from base64 import b64encode
from dataclasses import asdict, dataclass, field
from functools import cache
from importlib.resources import files

from jinja2 import Environment, Template

from cruzdiag import __version__, cause, changes, details, device
from cruzdiag.explain import Explanation
from cruzdiag.identity import Identity
from cruzdiag.last_report import heading
from cruzdiag.scan import ScanResult

KINDS = ("pc", "technical", "customer", "ai", "compare")
FORMATS = {"html": ".html", "md": ".md", "json": ".json"}
LONGEST_CASE, LONGEST_NOTES = 40, 2000
COMPANY = "Cruz Tech Support"
# Their command has an address that the technician wrote, which is only for the screen.
OWN_ADDRESS = ("own_site", "dns_blocked")

Texts = dict[str, str]


@dataclass(frozen=True)
class Block:
    """``kind`` is title, subtitle, text, note, list, steps, pairs, table or code."""

    kind: str
    text: str = ""
    rows: list = field(default_factory=list)


@dataclass(frozen=True)
class Case:
    """Everything that a document can say about a scan."""

    result: ScanResult
    found: Explanation
    who: Identity  # Without names if the technician hid them.
    details: dict
    names: set[str]  # The real ones, so the document for an AI can leave them out.
    system: str = ""
    sheet: list[device.Fact] = field(default_factory=list)
    number: str = ""
    notes: str = ""
    # What was changed and not undone: solution, date and how it ended. None if it is not known.
    solutions: list[tuple[str, str, str]] | None = field(default_factory=list)


def number(result: ScanResult) -> str:
    """Case number that is offered. The technician can write another one."""
    return f"CTS-{result.finished_at:%Y%m%d-%H%M}"


def _head(case: Case, texts: Texts) -> list[Block]:
    rows = [(texts["documents.case"], case.number)] if case.number else []
    rows.append((texts["home.date"], f"{case.result.finished_at:%Y-%m-%d %H:%M}"))
    rows += case.who.lines(texts)
    return [Block("pairs", rows=rows)]


def _incomplete(result: ScanResult, texts: Texts) -> list[Block]:
    if result.complete:
        return []
    count = texts["incomplete.count"].format(done=len(result.checks), total=result.total)
    return [Block("note", f"{texts['incomplete.title']}. {count}")]


def _conclusion(case: Case, texts: Texts) -> list[Block]:
    found = [Block("text", texts[f"verdict.{key}"]) for key in case.found.conclusion]
    return [Block("title", texts["root.conclusion"]), *found] if found else []


def _evidence(root: cause.Cause, texts: Texts) -> list[str]:
    return [
        f"{texts[f'check.{seen.check}']}: {texts[seen.data].format(**seen.values)}"
        for seen in root.evidence
    ]


def _rating(root: cause.Cause, texts: Texts) -> str:
    return f"{texts[f'status.{root.status}']} · {texts[f'confidence.{root.confidence}']}"


def _command(root: cause.Cause) -> str:
    return cause.COMMANDS[root.key] if root.key in OWN_ADDRESS else root.command


def _cause(root: cause.Cause, texts: Texts, fix: bool = True) -> list[Block]:
    blocks = [
        Block("subtitle", texts[f"{root.key}.title"]),
        Block("text", _rating(root, texts)),
        Block("list", rows=_evidence(root, texts)),
    ]
    if root.consequences:
        names = ", ".join(texts[f"check.{name}"] for name in root.consequences)
        blocks.append(Block("text", f"{texts['documents.consequences']}: {names}"))
    if root.related:
        title = texts[f"{root.related}.title"]
        blocks.append(Block("note", texts["root.related"].format(title=title)))
    if root.unsure:
        blocks.append(Block("note", texts["root.unsure"]))
    blocks.append(Block("text", texts[f"{root.key}.why"]))
    if fix:
        blocks += [
            Block("steps", rows=texts[f"{root.key}.steps"].strip().splitlines()),
            Block("text", texts[f"{root.key}.command"]),
            Block("code", _command(root)),
        ]
    return blocks


def _causes(case: Case, texts: Texts, fix: bool = True) -> list[Block]:
    result, found = case.result, case.found
    blocks = [Block("title", texts["documents.problems"])]
    for root in found.causes:
        blocks += _cause(root, texts, fix)
    if found.unsettled:
        blocks.append(Block("note", texts["root.unsettled"]))
    if not found.causes:
        early = result.to_review and not result.complete
        blocks.append(Block("text", texts["root.stopped_early" if early else "documents.none"]))
    if found.mechanical:
        blocks.append(Block("note", texts["root.mechanical"]))
    return blocks


def _care(case: Case, texts: Texts) -> list[Block]:
    rows = [texts[f"care.{key}"].format(**values) for key, values in case.found.care]
    return [Block("title", texts["root.care"]), Block("list", rows=rows)] if rows else []


def _checks(case: Case, texts: Texts) -> list[Block]:
    done = {check.name for check in case.result.checks}
    rows = [
        (
            texts[f"check.{check.name}"],
            texts[f"data.{check.data}"].format(**check.values),
            texts[f"status.{check.status}"],
        )
        for check in case.result.checks
    ]
    missing = [
        (texts[f"check.{name}"], texts["scan.not_reached"], texts["status.not_tested"])
        for name in case.result.steps
        if name not in done
    ]
    heads = tuple(texts[key] for key in ("report.check", "report.data", "report.result"))
    return [
        Block("title", texts["documents.checks"]),
        Block("table", rows=[heads, *rows, *missing]),
    ]


def _lists(found: dict, texts: Texts) -> list[Block]:
    blocks = []
    for title, rows in details.lines(found, texts):
        blocks += [Block("subtitle", title), Block("pairs", rows=rows)]
    return [Block("title", texts["details.title"]), *blocks] if blocks else []


def _notes(case: Case, texts: Texts) -> list[Block]:
    rows = [Block("text", line.strip()) for line in case.notes.splitlines() if line.strip()]
    return [Block("title", texts["documents.notes"]), *rows] if rows else []


def _sheet(case: Case, texts: Texts) -> list[Block]:
    hidden = {*device.PERSONAL, *(("device.pc_name", "device.user") if case.who.hidden else ())}
    rows = [
        (texts[fact.name], texts[fact.data].format(**fact.values))
        for fact in case.sheet
        if fact.name not in hidden
    ]
    return [Block("title", texts["device.title"]), Block("pairs", rows=rows)] if rows else []


def _solutions(case: Case, texts: Texts) -> list[Block]:
    if not case.solutions:
        return []
    rows = [
        (texts[f"fix.{key}"], f"{texts[f'outcome.{end}']} · {date}")
        for key, date, end in case.solutions
    ]
    return [
        Block("title", texts["solve.documents"]),
        Block("text", texts["solve.documents_text"]),
        Block("pairs", rows=rows),
    ]


def technical(case: Case, texts: Texts) -> list[Block]:
    return [
        *_head(case, texts),
        *_incomplete(case.result, texts),
        *_notes(case, texts),
        *_conclusion(case, texts),
        *_causes(case, texts),
        *_solutions(case, texts),
        *_care(case, texts),
        *_checks(case, texts),
        *_lists(case.details, texts),
        *_sheet(case, texts),
    ]


def customer(case: Case, texts: Texts) -> list[Block]:
    """In plain words: what was found and what is recommended, without commands."""
    result, blocks = case.result, []
    for root in case.found.causes:
        blocks.append(Block("subtitle", texts[f"{root.key}.title"]))
        if root.confidence == "to_watch":
            blocks.append(Block("text", texts["documents.maybe"]))
        blocks.append(Block("text", texts[f"{root.key}.why"]))
    if not blocks:
        blocks.append(Block("text", texts["documents.none"]))
    count = texts["documents.reviewed"].format(
        n=result.count("ok") + result.to_review, ok=result.count("ok")
    )
    if skipped := result.count("skipped"):
        count += " " + texts["done.skipped"].format(n=skipped)
    return [
        *_head(case, texts),
        *_incomplete(result, texts),
        Block("title", texts["documents.found"]),
        *blocks,
        *_conclusion(case, texts),
        *_solutions(case, texts),
        *_notes(case, texts),
        *_care(case, texts),
        Block("title", texts["documents.what"]),
        Block("text", count),
        *([Block("text", texts["documents.no_changes"])] if case.solutions == [] else []),
    ]


def assistant(case: Case, texts: Texts) -> list[Block]:
    """For an AI. It has no names, case number or notes, and no commands to run."""
    model = details.scrub(case.who.model, case.names)
    pc = [(texts["identity.model"], model)] if model else []
    if case.system:
        pc.append((texts["home.system"], case.system))
    asked = heading(case.result.symptom, texts)
    pc.append((texts["home.symptom"], f"{asked} ({texts[f'mode.{case.result.mode}_scan']})"))
    pc.append((texts["home.date"], f"{case.result.finished_at:%Y-%m-%d}"))
    return [
        Block("text", texts["documents.ai_who"]),
        Block("steps", rows=texts["documents.ai_ask"].strip().splitlines()),
        Block("note", texts["documents.ai_data"]),
        Block("title", texts["home.this_pc"]),
        Block("pairs", rows=pc),
        *_incomplete(case.result, texts),
        *_conclusion(case, texts),
        *_causes(case, texts, fix=False),
        *_checks(case, texts),
        *_lists(details.clean(case.details, case.names), texts),
    ]


def comparison(found: changes.Changes, texts: Texts) -> list[Block]:
    def when(scan: changes.Scan) -> str:
        mode = texts[f"mode.{scan.result.mode}_scan"]
        date = f"{scan.result.finished_at:%Y-%m-%d %H:%M}"
        return f"{date} · {heading(scan.result.symptom, texts)} · {mode}"

    def cell(check) -> str:
        if check is None:
            return texts["documents.not_done"]
        data = texts[f"data.{check.data}"].format(**check.values)
        return f"{texts[f'status.{check.status}']}: {data}"

    blocks = [
        Block(
            "pairs",
            rows=[
                (texts["documents.before"], when(found.before)),
                (texts["documents.after"], when(found.after)),
                *found.after.who.lines(texts),
            ],
        )
    ]
    if found.other_pc:
        blocks.append(Block("note", texts["documents.other_pc"]))
    for scan in (found.before, found.after):
        blocks += _incomplete(scan.result, texts)
    lists = {
        "solved": found.solved,
        "still": found.still,
        "new": found.new,
        "not_checked": found.not_checked,
    }
    for name, keys in lists.items():
        if keys:
            blocks.append(Block("title", texts[f"documents.{name}"]))
            blocks.append(Block("list", rows=[texts[f"{key}.title"] for key in keys]))
    if not any(lists.values()):
        blocks.append(Block("text", texts["documents.none_both"]))
    if found.from_logs:
        blocks.append(Block("note", texts["documents.from_logs"]))
    rows = [
        (
            texts[f"check.{(before or after).name}"],
            cell(before),
            cell(after),
            texts[f"documents.{kind}"],
        )
        for kind, before, after in found.checks
    ]
    blocks.append(Block("title", texts["documents.changed"]))
    if rows:
        heads = ("report.check", "documents.before", "documents.after", "documents.change")
        blocks.append(Block("table", rows=[tuple(texts[key] for key in heads), *rows]))
    blocks.append(Block("text", texts["documents.same_count"].format(n=found.same)))
    return blocks


def ticket(case: Case, texts: Texts) -> str:
    """Short plain text to paste in a ticket."""
    result, found = case.result, case.found
    title = f"{heading(result.symptom, texts)}, {texts[f'mode.{result.mode}_scan']}"
    lines = [
        f"CruzDiag {__version__}: {title}",
        *(f"{label}: {value}" for label, value in _head(case, texts)[0].rows),
        *(block.text for block in _incomplete(result, texts)),
    ]
    if found.conclusion:
        verdicts = " ".join(texts[f"verdict.{key}"] for key in found.conclusion)
        lines.append(f"{texts['root.conclusion']}: {verdicts}")
    lines += ["", texts["documents.problems"] + ":"]
    for root in found.causes:
        lines.append(f"- {texts[f'{root.key}.title']} ({_rating(root, texts)})")
        lines += [f"  {seen}" for seen in _evidence(root, texts)]
    if not found.causes:
        lines.append(f"- {texts['documents.none']}")
    counts = [
        f"{texts[f'status.{status}']}: {n}"
        for status in ("critical", "warning", "ok", "skipped", "not_tested")
        if (n := result.count(status))
    ]
    return "\n".join([*lines, "", ". ".join(counts) + "."]) + "\n"


def as_data(case: Case) -> str:
    """JSON for other programs: what the report has, and the diagnosis."""
    data = details.payload(case.result, case.who, case.details)
    data["case"] = case.number
    data["conclusion"] = case.found.conclusion
    data["causes"] = [asdict(root) | {"command": _command(root)} for root in case.found.causes]
    data["care"] = [{"key": key, "values": values} for key, values in case.found.care]
    data["solutions"] = case.solutions and [
        {"fix": key, "date": date, "outcome": end} for key, date, end in case.solutions
    ]
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def as_markdown(title: str, blocks: list[Block]) -> str:
    parts = [f"# {_plain(title)}"]
    for block in blocks:
        rows = block.rows
        if block.kind in ("title", "subtitle"):
            parts.append(f"{'##' if block.kind == 'title' else '###'} {_plain(block.text)}")
        elif block.kind == "note":
            parts.append(f"> {_plain(block.text)}")
        elif block.kind == "code":
            parts.append(f"```text\n{block.text}\n```")
        elif block.kind == "list":
            parts.append("\n".join(f"- {_plain(row)}" for row in rows))
        elif block.kind == "steps":
            parts.append("\n".join(f"{n}. {_plain(row)}" for n, row in enumerate(rows, 1)))
        elif block.kind == "pairs":
            parts.append("\n".join(f"- **{_plain(a)}:** {_plain(b)}" for a, b in rows))
        elif block.kind == "table":
            heads, *body = [f"| {' | '.join(map(_plain, row))} |" for row in rows]
            parts.append("\n".join([heads, "|" + " --- |" * len(rows[0]), *body]))
        else:
            parts.append(_plain(block.text))
    return "\n\n".join(parts) + "\n"


def as_text(blocks: list[Block]) -> str:
    """For the terminal."""
    lines = []
    for block in blocks:
        if block.text:
            lines.append(f"\n{block.text}" if block.kind in ("title", "subtitle") else block.text)
        for row in block.rows:
            lines.append(": ".join(row) if block.kind == "pairs" else " · ".join(_cells(row)))
    return "\n".join(lines)


def _cells(row: str | tuple) -> list[str]:
    return [f"- {row}"] if isinstance(row, str) else list(row)


def _plain(text: str) -> str:
    """Text that Markdown shows as it is, so a name cannot become a link, an image or a table."""
    text = " ".join(str(text).split())
    for sign, safe in (("\\", "\\\\"), ("`", "'"), ("*", "\\*"), ("|", "\\|"), ("<", "&lt;")):
        text = text.replace(sign, safe)
    return text.replace("](", "] (")


@cache
def _template() -> Template:
    source = files("cruzdiag").joinpath("templates", "document.html").read_text("utf-8")
    return Environment(autoescape=True, trim_blocks=True).from_string(source)


@cache
def _logo() -> str:
    image = files("cruzdiag").joinpath("ui", "mark-light.png").read_bytes()
    return f"data:image/png;base64,{b64encode(image).decode('ascii')}"


def as_html(title: str, blocks: list[Block], language: str, logo: bool = False) -> str:
    return _template().render(
        title=title,
        blocks=blocks,
        language=language,
        logo=_logo() if logo else "",
        company=COMPANY,
        version=__version__,
    )


def as_page(text: str, language: str) -> str:
    """Markdown or JSON inside a page, only to see it in the window before saving it."""
    return as_html("", [Block("raw", text)], language)


def write(
    kind: str,
    form: str,
    case: Case,
    texts: Texts,
    language: str,
    found: changes.Changes | None = None,
) -> tuple[str, str]:
    """Text of the document and the end of its file name. ``found`` is only for ``compare``."""
    if kind == "ai":
        form = "md"
    if form not in FORMATS or (form == "json" and kind != "technical"):
        raise ValueError("Unknown format")
    if form == "json":
        return as_data(case), FORMATS[form]
    title = texts[f"documents.{kind}_title"]
    if kind == "compare":
        if found is None:
            raise ValueError("There is nothing to compare")
        blocks = comparison(found, texts)
    else:
        blocks = {"technical": technical, "customer": customer, "ai": assistant}[kind](case, texts)
    if kind == "technical":
        title += f": {heading(case.result.symptom, texts)}"
    if form == "md":
        return as_markdown(title, blocks), FORMATS[form]
    return as_html(title, blocks, language, logo=kind in ("customer", "compare")), FORMATS[form]


def file_owner(kind: str, who: Identity) -> Identity:
    """The name of the file for an AI cannot have names either."""
    return who.without_names() if kind == "ai" else who
