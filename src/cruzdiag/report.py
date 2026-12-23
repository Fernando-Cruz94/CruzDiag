"""Client report: results and data of each check, with no root cause and no fix steps."""

from functools import cache
from importlib.resources import files
from pathlib import Path

from jinja2 import Environment, Template

from cruzdiag import __version__, storage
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
) -> str:
    """``heading`` replaces the name of the symptom, for the scans that have none."""
    return _template().render(
        result=result,
        t=texts,
        language=language,
        version=__version__,
        who=who.lines(texts),
        name=who.pc,
        heading=heading or texts[f"symptom.{result.symptom}"],
    )


def save(html: str, result: ScanResult, folder: Path, who: Identity) -> Path:
    """Save under a new name; an earlier report is never overwritten."""
    parts = ("CruzDiag", who.file_part(), f"{result.finished_at:%Y-%m-%d}")
    # The log must not have the names.
    return storage.save_new(html, folder, "_".join(filter(None, parts)), ".html", "report.html")
