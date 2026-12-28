"""Report of a PC: results and data of each check, with no root cause and no fix steps.

It is one file. The technician edition can open it on another PC (``received.py``), and what it
reads there is also at the end of the page, so nothing in the file is hidden.
"""

from functools import cache
from importlib.resources import files
from pathlib import Path

from jinja2 import Environment, Template

from cruzdiag import __version__, details, storage
from cruzdiag.identity import Identity
from cruzdiag.scan import ScanResult


@cache
def _template() -> Template:
    source = files("cruzdiag").joinpath("templates", "client_report.html").read_text("utf-8")
    return Environment(autoescape=True).from_string(source)


def render(
    result: ScanResult,
    texts: dict[str, str],
    language: str,
    who: Identity,
    heading: str | None = None,
    evidence: dict | None = None,
) -> str:
    """``heading`` replaces the name of the symptom, for the scans that have none.

    ``evidence`` is what ``details.collect`` chose from the answers of Windows.
    """
    found = details.fit(evidence or details.collect({}))
    return _template().render(
        result=result,
        t=texts,
        language=language,
        version=__version__,
        who=who.lines(texts),
        name=who.pc,
        heading=heading or texts[f"symptom.{result.symptom}"],
        sections=details.lines(found, texts),
        data_id=details.DATA_ID,
        data=details.as_json(details.payload(result, who, found)),
    )


def save(
    text: str,
    result: ScanResult,
    folder: Path,
    who: Identity,
    kind: str = "",
    suffix: str = ".html",
) -> Path:
    """Save under a new name; an earlier report is never overwritten. ``kind`` ends the name."""
    parts = ("CruzDiag", who.file_part(), f"{result.finished_at:%Y-%m-%d}", kind)
    # The log must not have the names.
    stem = "_".join(filter(None, parts))
    return storage.save_new(text, folder, stem, suffix, f"report{suffix}")
