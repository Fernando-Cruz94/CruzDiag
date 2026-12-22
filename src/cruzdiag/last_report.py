"""What the technician's last saved report said. Home shows it.

Technician only. The file has counts, the symptom and where the report is; never its contents.
"""

import json
from datetime import datetime
from pathlib import Path

from cruzdiag import crash, storage
from cruzdiag.scan import ScanResult

COUNTED = ("critical", "warning", "skipped")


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
    try:
        storage.replace(_file(folder), json.dumps(data, indent=2))
    except OSError as error:
        crash.log.warning("last report not remembered: %s", type(error).__name__)


def read(folder: Path) -> dict | None:
    """None if there is none, if it was deleted or moved, or if the file is damaged."""
    try:
        data = json.loads(_file(folder).read_text("utf-8"))
        path = Path(data["path"])
        if path.suffix != ".html" or not path.is_file():
            return None
        return {
            "symptom": str(data["symptom"]),
            "date": datetime.fromisoformat(data["date"]).isoformat(),
            "complete": bool(data["complete"]),
            "counts": {status: int(data["counts"][status]) for status in COUNTED},
            "path": str(path),
        }
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
