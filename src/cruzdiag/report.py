"""Client report: results and data of each check, with no root cause and no fix steps."""

from importlib.resources import files
from pathlib import Path

from jinja2 import Environment

from cruzdiag import __version__, storage
from cruzdiag.scan import ScanResult


def render(
    result: ScanResult, texts: dict[str, str], language: str, heading: str | None = None
) -> str:
    """``heading`` replaces the name of the symptom, for the scans that have none."""
    source = files("cruzdiag").joinpath("templates", "client_report.html").read_text("utf-8")
    template = Environment(autoescape=True).from_string(source)
    return template.render(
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
