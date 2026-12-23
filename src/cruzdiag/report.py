"""Client report: results and data of each check, with no root cause and no fix steps."""

from functools import cache
from importlib.resources import files
from pathlib import Path

from jinja2 import Environment, Template

from cruzdiag import __version__, storage
from cruzdiag.scan import ScanResult


@cache
def _template() -> Template:
    source = files("cruzdiag").joinpath("templates", "client_report.html").read_text("utf-8")
    return Environment(autoescape=True).from_string(source)


def render(
    result: ScanResult, texts: dict[str, str], language: str, heading: str | None = None
) -> str:
    """``heading`` replaces the name of the symptom, for the scans that have none."""
    return _template().render(
        result=result,
        t=texts,
        language=language,
        version=__version__,
        heading=heading or texts[f"symptom.{result.symptom}"],
    )


def save(html: str, result: ScanResult, folder: Path) -> Path:
    """Save under a new name; an earlier report is never overwritten."""
    stem = f"CruzDiag-report-{result.finished_at:%Y-%m-%d-%H%M%S}"
    return storage.save_new(html, folder, stem, ".html")
