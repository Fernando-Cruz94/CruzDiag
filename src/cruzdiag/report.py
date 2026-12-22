"""Client report: results and data of each check, with no root cause and no fix steps."""

from importlib.resources import files
from pathlib import Path

from jinja2 import Environment

from cruzdiag import __version__
from cruzdiag.scan import ScanResult


def render(result: ScanResult, texts: dict[str, str], language: str) -> str:
    source = files("cruzdiag").joinpath("templates", "client_report.html").read_text("utf-8")
    template = Environment(autoescape=True).from_string(source)
    return template.render(result=result, t=texts, language=language, version=__version__)


def save(html: str, result: ScanResult, folder: Path) -> Path:
    """Save under a new name; an earlier report is never overwritten."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"CruzDiag-report-{result.finished_at:%Y-%m-%d-%H%M%S}"
    number = 1
    while True:
        path = folder / (f"{stem}.html" if number == 1 else f"{stem}-{number}.html")
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(html)
            return path
        except FileExistsError:
            number += 1
