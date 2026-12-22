"""Technician window. The client edition does not include this module."""

import os
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from cruzdiag import app, crash, device, disk, last_report, network, performance, scan, settings
from cruzdiag import temporary as temp
from cruzdiag.model import Step

SYMPTOMS = ("no_internet", "slow_pc", "low_disk", "apps_closing", "no_audio")
# Every real check once. The network goes last: when one of its layers fails, the rest is
# not tested, and that must not reach the checks of the PC.
FULL = tuple(
    {
        step.name: step for step in (*performance.STEPS, *disk.STEPS, temp.STEP, *network.STEPS)
    }.values()
)
PC_SUMMARY = ("device.system", "check.memory", "check.windows_disk", "device.restart")


def plan(symptom: str, names: Sequence[str] = ()) -> Sequence[Step]:
    """Checks of a symptom, or the ones chosen by hand (``manual``), in the order they run.

    Each network layer needs the ones before it. Without them, the scan could blame the wrong
    one, so choosing a layer also brings the earlier ones.
    """
    if symptom == "full":
        return FULL
    if symptom != "manual":
        return () if symptom in scan.SAMPLES else scan.PLANS[symptom]
    if unknown := set(names) - {step.name for step in FULL}:
        raise ValueError(f"Unknown checks: {len(unknown)}")
    last = max((n for n, step in enumerate(FULL) if step.layer and step.name in names), default=-1)
    return tuple(s for n, s in enumerate(FULL) if s.name in names or (s.layer and n < last))


def _row(name: str) -> dict:
    """A symptom to choose. Without steps it is not available yet."""
    steps = plan(name)
    return {"name": name, "steps": [s.name for s in steps], "seconds": scan.seconds(steps)}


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
            "modules": [
                {"name": s.name, "seconds": s.seconds, "cost": s.cost, "layer": s.layer}
                for s in FULL
            ],
            "last": last and {key: last[key] for key in last if key != "path"},
        }

    @app.reported
    def start_checks(self, symptom: str, names: list[str]) -> dict:
        """``names`` only counts when the checks are chosen by hand."""
        steps = plan(symptom, names)
        if not steps:
            raise ValueError("There is nothing to check")
        return self._start(symptom, steps, settings.limits(self._settings))

    def _state(self) -> dict:
        session = self._current()
        # The progress goes first: a check that ends in between is only shown a bit earlier.
        return session.progress() | {
            "steps": [step.name for step in session.steps],
            "checks": [asdict(check) for check in list(session.result.checks)],
            "events": [
                {"time": f"{e.time:%H:%M:%S}", "corrected": e.corrected, **asdict(e.check)}
                for e in list(session.events)
            ],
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
