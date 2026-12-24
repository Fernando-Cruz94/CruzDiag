"""Technician window. The client edition does not include this module."""

import os
from collections.abc import Callable, Sequence
from dataclasses import asdict, fields
from pathlib import Path

import webview

from cruzdiag import (
    admin,
    app,
    closings,
    crash,
    deep,
    device,
    devices,
    drivers,
    events,
    explain,
    firmware,
    full,
    i18n,
    kernel,
    last_report,
    processes,
    report,
    scan,
    services,
    settings,
    startup,
    updates,
)
from cruzdiag.model import LEVELS, MODES, Limits, Step

# "I'm not sure" is of the client. The technician has the full diagnosis.
SYMPTOMS = tuple(name for name in scan.PLANS if name != "not_sure")
FULL = scan.EVERY
ADVANCED, HISTORY, DEEP = full.ADVANCED, full.HISTORY, deep.STEPS
ORDER = tuple(MODES)  # Each mode has the checks of the ones before it.
# Which of the advanced checks each symptom adds. The general diagnosis adds them all.
ADDED = {
    "no_internet": ("devices", "antivirus", "firewall"),
    "slow_pc": ("disk_health", "events", "antivirus"),
    "apps_closing": ("events", "services"),
    "no_audio": ("devices",),
}
# And which ones of the Full mode.
ADDED_FULL = {
    "no_internet": ("drivers",),
    "slow_pc": (
        *("kernel_reports", "drivers", "graphics", "stability", "committed"),
        *("power_plan", "battery"),
    ),
    "apps_closing": (
        *("kernel_reports", "dumps", "update_failures", "graphics", "stability", "committed"),
    ),
    "no_audio": ("drivers",),
}
# And of the Deep mode.
ADDED_DEEP = {
    "no_internet": ("connection",),
    "slow_pc": ("file_system", "component_store", "system_files", "disk_read"),
    "low_disk": ("file_system",),
    "apps_closing": ("file_system", "component_store", "system_files", "disk_read"),
    "no_audio": ("component_store", "system_files"),
}
# Without the .exe, Python opens the window again.
WINDOW = (
    "from cruzdiag import crash, settings, tech; crash.start_log(crash.default_folder()); "
    "tech.open_window(settings.default_path())"
)
PC_SUMMARY = (
    "device.pc_name",
    "device.user",
    "device.system",
    "check.memory",
    "check.windows_disk",
    "device.restart",
)


def plan(
    symptom: str, names: Sequence[str] = (), level: str = "basic", mode: str = "quick"
) -> Sequence[Step]:
    """Checks of a symptom, or the ones chosen by hand (``manual``), in the order they run.

    Each network layer needs the ones before it. Without them, the scan could blame the wrong
    one, so choosing a layer also brings the earlier ones.
    """
    if level not in LEVELS or mode not in MODES:
        raise ValueError("Unknown level or mode")
    added, long = (
        tuple(
            step
            for step in steps
            if (step.level == "basic" or level == "advanced")
            and ORDER.index(step.mode) <= ORDER.index(mode)
        )
        for steps in ((*ADVANCED, *HISTORY), DEEP)
    )
    every = (*added, *FULL, *long)
    if symptom == "full":
        return every
    if symptom != "manual":
        if symptom not in scan.PLANS:
            raise ValueError("Unknown symptom")
        wanted = (*ADDED.get(symptom, ()), *ADDED_FULL.get(symptom, ()))
        return (
            *(step for step in added if step.name in wanted),
            *scan.PLANS[symptom],
            *(step for step in long if step.name in ADDED_DEEP.get(symptom, ())),
        )
    if unknown := set(names) - {step.name for step in every}:
        raise ValueError(f"Unknown checks: {len(unknown)}")
    last = max((n for n, step in enumerate(every) if step.layer and step.name in names), default=-1)
    return tuple(s for n, s in enumerate(every) if s.name in names or (s.layer and n < last))


def _row(name: str, extra: int, level: str, mode: str) -> dict:
    steps = plan(name, level=level, mode=mode)
    names = [step.name for step in steps]
    return {
        "name": name,
        "steps": names,
        "seconds": scan.seconds(steps) + extra * ("web" in names),
        "level": max((step.level for step in steps), key=LEVELS.index, default="basic"),
    }


def ask_folder(start: Path) -> str | None:
    """Let the technician choose a folder. None if the question was cancelled."""
    chosen = webview.windows[0].create_file_dialog(
        webview.FileDialog.FOLDER, directory=str(start) if start.is_dir() else ""
    )
    return chosen[0] if chosen else None


class TechApi(app.Api):
    """Methods only the technician's interface can call."""

    _page = "tech.html"
    _technician = True
    _usage: processes.Usage | None = None  # Measures the programs during a scan.
    _reading = ""  # Part of the device sheet that is being read.
    _advanced: scan.ScanSession | None = None  # Reads the advanced part of the sheet.

    @app.reported
    def set_theme(self, theme: str) -> dict:
        if theme not in settings.THEMES:
            return {"ok": False, "reason": "Unknown theme"}
        self._theme = self._settings.theme = theme
        return self._save_settings()

    @app.reported
    def set_level(self, level: str) -> dict:
        if level not in LEVELS:
            return {"ok": False, "reason": "Unknown level"}
        self._settings.level = level
        return self._save_settings()

    @app.reported
    def set_mode(self, mode: str) -> dict:
        if mode not in MODES:
            return {"ok": False, "reason": "Unknown mode"}
        self._settings.mode = mode
        return self._save_settings()

    @app.reported
    def restart_as_admin(self) -> bool:
        """Windows asks for the permission. If it is given, this window closes."""
        return app.close_if(admin.open_again(WINDOW))

    @app.reported
    def home(self) -> dict:
        last = last_report.read(self._path.parent)
        extra = int(bool(self._settings.test_sites))  # Seconds to open the own sites.
        level, mode = self._settings.level, self._settings.mode
        return {
            "level": level,
            "mode": mode,
            "admin": admin.is_admin(),
            "symptoms": [_row(name, extra, level, mode) for name in (*SYMPTOMS, "full")],
            "modules": [
                {
                    "name": s.name,
                    "seconds": s.seconds + extra * (s.name == "web"),
                    "cost": s.cost,
                    "layer": s.layer,
                    "level": s.level,
                    "mode": s.mode,
                }
                for s in (*ADVANCED, *HISTORY, *FULL, *DEEP)
            ],
            "last": last and {key: last[key] for key in last if key != "path"},
        }

    @app.reported
    def start_checks(self, symptom: str, names: list[str]) -> dict:
        """``names`` only counts when the checks are chosen by hand."""
        self._need_consent()
        mode = self._settings.mode
        steps = plan(symptom, names, self._settings.level, mode)
        if not steps:
            raise ValueError("There is nothing to check")
        if self._advanced:  # It would make this scan slower.
            self._advanced.cancel()
        measured = {"memory", "processor"} & {step.name for step in steps}
        self._usage = processes.Usage() if measured else None
        return self._start(symptom, steps, settings.limits(self._settings), mode)

    @app.reported
    def explain(self) -> dict:
        """The causes and what goes with them. The names are only shown on screen."""
        session, usage = self._current(), self._usage
        result = session.result
        done = {check.name for check in result.checks if check.status != "skipped"}
        top = {}
        if usage and result.complete:
            measured = zip(("memory", "processor"), usage.top(), strict=True)
            top = {name: programs for name, programs in measured if name in done}
        found = explain.explain(
            result, self._settings.dns_servers, self._settings.test_sites, facts=session.facts
        )
        return {
            "causes": [asdict(root) for root in found.causes],
            "servers": list(found.servers.items()),
            "sites": list(found.sites.items()),
            "closed": len(found.closed),
            "unsettled": found.unsettled,
            "mechanical": found.mechanical,
            "clean": found.clean,
            "conclusion": found.conclusion,
            "care": found.care,
            "programs": top,
            "closings": closings.programs(session.facts),
            "services": services.problems(session.facts),
            "devices": devices.problems(session.facts),
            "events": events.unclassified(session.facts),
            "reports": kernel.reports(session.facts),
            "updates": updates.failures(session.facts),
            "drivers": drivers.names(session.facts),
            "cards": drivers.cards(session.facts),
            "bios": firmware.bios(session.facts),
            "startup": startup.programs(session.facts)
            if result.complete and "startup" in done
            else None,
        }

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
        """Short summary for Home. The network addresses are not even read."""
        self._need_consent()
        parts = [part for part in device.PARTS if part[0] in PC_SUMMARY]
        sheet = device.read(
            record=self._crashes.record, limits=settings.limits(self._settings), parts=parts
        )
        shown = [fact for fact in sheet.facts if fact.name in PC_SUMMARY]
        return [
            {"name": f.name, "data": f.data, "values": f.values, "skipped": f.status == "skipped"}
            for f in shown
        ]

    @app.reported
    def device_sheet(self) -> dict:
        """The whole sheet, without the personal data, which is not even read."""
        self._need_consent()

        def doing(name: str) -> None:
            self._reading = name

        sheet = device.read(
            record=self._crashes.record, doing=doing, limits=settings.limits(self._settings)
        )
        return {
            "date": f"{sheet.taken_at:%Y-%m-%d %H:%M}",
            "facts": [asdict(fact) for fact in sheet.facts if fact.name not in device.PERSONAL],
        }

    @app.reported
    def device_reading(self) -> str:
        return self._reading

    @app.reported
    def start_advanced(self) -> dict:
        """Read the advanced part of the sheet, which goes on after this answer."""
        self._need_consent()
        if self._advanced:
            self._advanced.cancel()
        self._advanced = device.start_advanced(
            self._crashes.record, settings.limits(self._settings)
        )
        return self.advanced_facts()

    @app.reported
    def advanced_facts(self) -> dict:
        """What the advanced part has so far."""
        session = self._advanced
        if session is None:
            raise RuntimeError("The advanced part has not been started")
        # The progress goes first: a fact that arrives in between is only shown a bit earlier.
        return session.progress() | {
            "groups": [
                {"title": title, "facts": [asdict(fact) for fact in facts]}
                for title, facts in device.advanced(session)
            ],
            "complete": session.result.complete,
        }

    @app.reported
    def personal_data(self) -> list[dict]:
        """Only when the technician asks to see it. It is not kept here."""
        self._need_consent()
        sheet = device.read(personal=True, record=self._crashes.record, parts=())
        return [asdict(fact) for fact in sheet.facts]

    @app.reported
    def preview(self) -> str:
        """The same report that ``save_report`` writes."""
        return self._report(self._current().result)

    def _report(self, result: scan.ScanResult) -> str:
        texts = i18n.load(self._language, technician=True)
        heading = last_report.heading(result.symptom, texts)
        return report.render(result, texts, self._language, self._identity(), heading)

    def _was_saved(self, result: scan.ScanResult) -> None:
        last_report.remember(result, self._saved, self._path.parent)

    @app.reported
    def options(self) -> dict:
        """What Settings shows, besides the language and the theme."""
        return {
            "folder": str(self._folder),
            "default_folder": not self._settings.reports_folder,
            "limits": asdict(settings.limits(self._settings)),
            "servers": self._settings.dns_servers,
            "sites": self._settings.test_sites,
            "max_servers": settings.MAX_SERVERS,
            "max_sites": settings.MAX_SITES,
        }

    @app.reported
    def choose_folder(self) -> dict:
        chosen = ask_folder(self._folder)
        if chosen is None:
            return {"ok": True, "changed": False}
        try:
            settings.prepare_folder(Path(chosen))
        except (OSError, ValueError) as error:
            return {"ok": False, "folder_error": crash.reason(error)}
        return self._use_folder(chosen)

    @app.reported
    def reset_folder(self) -> dict:
        return self._use_folder("")

    def _use_folder(self, folder: str) -> dict:
        self._settings.reports_folder = folder
        self._folder = settings.reports_folder(self._settings)
        self._saved = None  # The next report goes to the new folder.
        return {"changed": True, **self._save_settings()}

    @app.reported
    def set_limit(self, name: str, texts: list[str]) -> dict:
        """``texts`` are Warning and Critical as they were written."""
        if name not in {field.name for field in fields(Limits)}:
            raise ValueError("Unknown limit")
        try:
            if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
                return {"ok": False, "wrong": 0}
            values = [int(text) for text in texts]
            Limits(**{name: tuple(values)})
        except ValueError:
            return {"ok": False, "wrong": 0}
        self._settings.limits[name] = values
        return {"clean": [str(value) for value in values], **self._save_settings()}

    @app.reported
    def set_servers(self, texts: list[str]) -> dict:
        return self._set_list("dns_servers", texts, settings.clean_server, settings.MAX_SERVERS)

    @app.reported
    def set_sites(self, texts: list[str]) -> dict:
        return self._set_list("test_sites", texts, settings.clean_site, settings.MAX_SITES)

    def _set_list(
        self, name: str, texts: list[str], clean: Callable[[str], str], most: int
    ) -> dict:
        """Save the lines that are not empty. ``wrong`` is the first one that does not work."""
        if not isinstance(texts, list) or len(texts) > most:
            return {"ok": False, "wrong": 0}
        cleaned = []
        for number, text in enumerate(texts[:most]):
            try:
                cleaned.append(clean(text) if text.strip() else "")
            except (ValueError, AttributeError, TypeError):
                return {"ok": False, "wrong": number}
        values = list(dict.fromkeys(filter(None, cleaned)))
        if name == "dns_servers" and not values:
            return {"ok": False, "wrong": 0}
        setattr(self._settings, name, values)
        return {"clean": cleaned, **self._save_settings()}

    @app.reported
    def reset_tests(self) -> dict:
        """The default limits and DNS servers, and no sites."""
        settings.reset_tests(self._settings)
        return self._save_settings()


def open_window(path: Path) -> int:
    current, _ = settings.load(path)
    folder = settings.reports_folder(current)
    return app.run(lambda crashes: TechApi(path, folder, crashes=crashes), current.language)
