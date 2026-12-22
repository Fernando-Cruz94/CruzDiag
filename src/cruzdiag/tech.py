"""Technician window. The client edition does not include this module."""

import os
from pathlib import Path

from cruzdiag import app, crash, device, disk, last_report, network, performance, scan, settings
from cruzdiag import temporary as temp

SYMPTOMS = ("no_internet", "slow_pc", "low_disk", "apps_closing", "no_audio")
# Every real check once. The network goes last: when one of its layers fails, the rest is
# not tested, and that must not reach the checks of the PC.
FULL = tuple(
    {
        step.name: step for step in (*performance.STEPS, *disk.STEPS, temp.STEP, *network.STEPS)
    }.values()
)
PC_SUMMARY = ("device.system", "check.memory", "check.windows_disk", "device.restart")


def _row(name: str) -> dict:
    """A symptom of Home. Without checks it is not available yet."""
    if name in scan.SAMPLES:
        return {"name": name, "checks": 0, "seconds": 0}
    steps = FULL if name == "full" else scan.PLANS[name]
    return {"name": name, "checks": len(steps), "seconds": scan.seconds(steps)}


class TechApi(app.Api):
    """Methods only the technician's interface can call."""

    _page = "tech.html"
    _technician = True

    @app.reported
    def set_theme(self, theme: str) -> dict:
        if theme not in settings.THEMES:
            return {"ok": False, "reason": "Unknown theme"}
        self._theme = self._settings.theme = theme
        return self._save_settings()

    @app.reported
    def home(self) -> dict:
        last = last_report.read(self._path.parent)
        return {
            "symptoms": [_row(name) for name in (*SYMPTOMS, "full")],
            "last": last and {key: last[key] for key in last if key != "path"},
        }

    @app.reported
    def open_last(self) -> dict:
        last = last_report.read(self._path.parent)
        if last is None:
            return {"ok": False, "reason": ""}
        try:
            os.startfile(last["path"])
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}

    @app.reported
    def this_pc(self) -> list[dict]:
        """Short summary for Home. The personal data is not even read."""
        if not self._settings.accepted:
            raise PermissionError("Consent is required before reading this PC")
        parts = [part for part in device.PARTS if part[0] in PC_SUMMARY]
        sheet = device.read(
            record=self._crashes.record, limits=settings.limits(self._settings), parts=parts
        )
        shown = [fact for fact in sheet.facts if fact.name in PC_SUMMARY]
        return [
            {"name": f.name, "data": f.data, "values": f.values, "skipped": f.status == "skipped"}
            for f in shown
        ]


def open_window(path: Path) -> int:
    current, _ = settings.load(path)
    folder = settings.reports_folder(current)
    return app.run(lambda crashes: TechApi(path, folder, crashes=crashes), current.language)
