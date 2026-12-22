"""Client report: results and data of each check, with no root cause and no fix steps."""

import os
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
    """Write through a temporary file, so a failure never leaves half a file."""
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f".{stem}-{os.getpid()}.tmp"
    try:
        temporary.write_text(text, encoding="utf-8")
        number = 1
        while True:
            path = folder / (f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}")
            try:
                temporary.rename(path)  # On Windows this never replaces an existing file.
                return path
            except FileExistsError:
                number += 1
    finally:
        temporary.unlink(missing_ok=True)
