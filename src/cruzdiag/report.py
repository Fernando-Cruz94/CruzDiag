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
    return save_new(html, folder, f"CruzDiag-report-{result.finished_at:%Y-%m-%d-%H%M%S}", ".html")


def save_new(text: str, folder: Path, stem: str, suffix: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    number = 1
    while True:
        path = folder / (f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}")
        try:
            with path.open("x", encoding="utf-8") as file:
                file.write(text)
            return path
        except FileExistsError:
            number += 1
