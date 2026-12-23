"""What the technician's last saved report said. Home shows it.

Technician only. The file has counts, the symptom and where the report is; never its contents.
"""

import contextlib
import json
from datetime import datetime
from pathlib import Path

from cruzdiag import storage
from cruzdiag.scan import PLANS, ScanResult

COUNTED = ("critical", "warning", "skipped")
# These scans are not a symptom, so their report needs another heading.
HEADINGS = {"full": "home.full_name", "manual": "reports.by_hand"}


def heading(symptom: str, texts: dict[str, str]) -> str:
    """What a scan of the technician is called, on screen and in its report."""
    return texts[HEADINGS.get(symptom, f"symptom.{symptom}")]


def _file(folder: Path) -> Path:
    return folder / "last_report.json"


def remember(result: ScanResult, saved: Path, folder: Path) -> None:
    """The report is already saved, so a failure here only leaves Home without it."""
    data = {
        "symptom": result.symptom,
        "date": result.finished_at.isoformat(timespec="seconds"),
        "complete": result.complete,
        "counts": {status: result.count(status) for status in COUNTED},
        "path": str(saved),
    }
    with contextlib.suppress(OSError):  # It is already in the log.
        storage.replace(_file(folder), json.dumps(data, indent=2))


def read(folder: Path) -> dict | None:
    """None if there is none, if it was deleted or moved, or if the file is damaged."""
    try:
        data = json.loads(_file(folder).read_text("utf-8"))
        path = Path(data["path"])
        if not path.is_absolute() or path.suffix != ".html" or not path.is_file():
            return None
        if data["symptom"] not in (*PLANS, *HEADINGS) or type(data["complete"]) is not bool:
            return None
        counts = {status: data["counts"][status] for status in COUNTED}
        if any(type(n) is not int or n < 0 for n in counts.values()):
            return None
        return {
            "symptom": data["symptom"],
            "date": datetime.fromisoformat(data["date"]).isoformat(),
            "complete": data["complete"],
            "counts": counts,
            "path": str(path),
        }
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
