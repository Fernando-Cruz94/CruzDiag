"""Technician window. The client edition does not include this module."""

import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import asdict, fields, replace
from datetime import date
from pathlib import Path

import webview

from cruzdiag import (
    admin,
    app,
    cause,
    changes,
    closings,
    crash,
    deep,
    details,
    device,
    devices,
    documents,
    drivers,
    events,
    explain,
    firmware,
    full,
    i18n,
    identity,
    installed,
    kernel,
    last_report,
    processes,
    received,
    releases,
    report,
    scan,
    services,
    settings,
    startup,
    storage,
    updates,
)
from cruzdiag.explain import Explanation
from cruzdiag.model import LEVELS, MODES, Limits, Skipped, Step
from cruzdiag.solutions import changes as fixing
from cruzdiag.solutions import engine, fixes, places
from cruzdiag.solutions.system import Refused

# "I'm not sure" is of the client. The technician has the full diagnosis.
SYMPTOMS = tuple(name for name in scan.PLANS if name != "not_sure")
FULL = scan.EVERY
ADVANCED, HISTORY, DEEP = full.ADVANCED, full.HISTORY, deep.STEPS
ORDER = tuple(MODES)  # Each mode has the checks of the ones before it.
# The tabs of the window. Every check has one, and a test makes sure of it.
CATEGORIES = {
    "disk": (
        *("windows_disk", "space", "temporary", "other_disks", "disk_type", "disk_health"),
        *("file_system", "disk_read"),
    ),
    "perf": (
        *("memory", "committed", "processor", "startup", "power_plan", "battery"),
        "installed",
    ),
    "net": ("adapter", "local_ip", "router", "internet_ip", "dns", "web", "connection"),
    "win": (
        *("services", "updates", "update_failures", "pending_restart", "windows_settings"),
        *("system_files", "component_store"),
    ),
    "sec": ("antivirus", "firewall", "bitlocker", "tpm", "bios"),
    "dev": ("devices", "drivers", "graphics", "audio", "audio_output", "audio_volume"),
    "fail": ("events", "closings", "kernel_reports", "dumps", "stability", "recent"),
}
# The tabs of the cleaning.
PLACE_TABS = {
    "temporary": ("temporary", "windows_temporary"),
    "browsers": tuple(places.BROWSERS),
    "graphics": ("graphics", "thumbnails"),
    "windows": ("updates", "old_windows"),
    "leftovers": ("recycle_bin", "dumps"),
}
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
        *("kernel_reports", "dumps", "recent", "update_failures", "graphics", "stability"),
        "committed",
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


def _tab(name: str, tabs: dict[str, tuple[str, ...]]) -> str:
    return next(tab for tab, names in tabs.items() if name in names)


def ask_folder(start: Path) -> str | None:
    """Let the technician choose a folder. None if the question was cancelled."""
    chosen = webview.windows[0].create_file_dialog(
        webview.FileDialog.FOLDER, directory=str(start) if start.is_dir() else ""
    )
    return chosen[0] if chosen else None


def ask_file(start: Path, kind: str) -> str | None:
    """Let the technician choose a file to open. None if the question was cancelled."""
    chosen = webview.windows[0].create_file_dialog(
        webview.FileDialog.OPEN,
        directory=str(start) if start.is_dir() else "",
        file_types=(f"CruzDiag (*.{kind})",),
    )
    return chosen[0] if chosen else None


class TechApi(app.Api):
    """Methods only the technician's interface can call."""

    _page = "tech.html"
    _technician = True
    _usage: processes.Usage | None = None  # Measures the programs during a scan.
    _reading = ""  # Part of the device sheet that is being read.
    _advanced: scan.ScanSession | None = None  # Reads the advanced part of the sheet.
    _found: tuple[object, Explanation] | None = None  # A scan and what explains it.
    _other: received.Received | None = None  # The report to compare with.
    _document: Path | None = None  # The last document that was saved, if it is not the report.
    _sheet: device.Sheet | None = None

    def __init__(self, *args, **options) -> None:
        super().__init__(*args, **options)
        self._explaining = threading.Lock()
        self._engine = engine.Engine(self._path.parent)
        self._shown = ("", "", False)  # Token of the last preview, its mode and if it is an undo.
        self._solved: dict[str, str] = {}  # Causes of this scan, and how their solution ended.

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
        can_solve = self._mode_now() != "off"
        return {
            "level": level,
            "mode": mode,
            "admin": admin.is_admin(),
            "can_solve": can_solve,
            "fixes": list(fixes.FIXES) if can_solve else [],
            "places": [{"id": name, "tab": _tab(name, PLACE_TABS)} for name in places.PLACES]
            if can_solve
            else [],
            "categories": list(CATEGORIES),
            "symptoms": [_row(name, extra, level, mode) for name in (*SYMPTOMS, "full")],
            "modules": [
                {
                    "name": s.name,
                    "category": _tab(s.name, CATEGORIES),
                    "seconds": s.seconds + extra * (s.name == "web"),
                    "cost": s.cost,
                    "layer": s.layer,
                    "level": s.level,
                    "mode": s.mode,
                }
                for s in (*ADVANCED, *HISTORY, *FULL, *DEEP)
            ],
            "last": last and {key: last[key] for key in last if key != "path"},
            "unfinished": self._operations(self._unfinished()),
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
        self._other = self._document = None  # They were about the scan before.
        self._solved = {}
        self._engine.forget()
        measured = {"memory", "processor"} & {step.name for step in steps}
        self._usage = processes.Usage() if measured else None
        return self._start(symptom, steps, settings.limits(self._settings), mode)

    @app.reported
    def explain(self) -> dict:
        """The causes and what goes with them. The names are only shown on screen."""
        session, usage = self._current(), self._usage
        result, facts = session.result, session.facts
        done = {check.name for check in result.checks if check.status != "skipped"}
        top = {}
        if usage and result.complete:
            measured = zip(("memory", "processor"), usage.top(), strict=True)
            top = {name: programs for name, programs in measured if name in done}
        found = self._explanation()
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
            "closings": closings.programs(facts),
            "services": services.problems(facts),
            "devices": devices.problems(facts),
            "events": events.unclassified(facts),
            "reports": kernel.reports(facts),
            "updates": updates.failures(facts),
            "drivers": drivers.names(facts),
            "cards": drivers.cards(facts),
            "bios": firmware.bios(facts),
            "installed": installed.names(facts),
            "recent": installed.recent(facts),
            "space": details.places(facts),
            "startup": startup.programs(facts) if result.complete and "startup" in done else None,
        }

    def _explanation(self) -> Explanation:
        """Only once for each scan, because it may ask other DNS servers or open sites."""
        session = self._current()
        with self._explaining:
            if self._found is None or self._found[0] is not session:
                here = not isinstance(session, received.Received)
                # The network of this PC says nothing about the one of a report that arrived.
                servers = self._settings.dns_servers if here else ()
                sites = self._settings.test_sites if here else ()
                found = explain.explain(session.result, servers, sites, facts=session.facts)
                self._found = session, found
            return self._found[1]

    def _state(self) -> dict:
        session = self._current()
        # The progress goes first: a check that ends in between is only shown a bit earlier.
        return session.progress() | {
            "steps": list(session.result.steps),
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

        sheet = self._sheet = device.read(
            record=self._crashes.record, doing=doing, limits=settings.limits(self._settings)
        )
        return {
            "date": f"{sheet.taken_at:%Y-%m-%d %H:%M}",
            "facts": [asdict(fact) for fact in sheet.facts if fact.name not in device.PERSONAL],
        }

    def _read_sheet(self) -> device.Sheet:
        """The one that was already read, if there is one."""
        self._need_consent()
        if self._sheet is None:
            limits = settings.limits(self._settings)
            self._sheet = device.read(record=self._crashes.record, limits=limits)
        return self._sheet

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
    def open_report(self) -> dict:
        """Open the report of another PC, and leave it as if its scan had just ended."""
        answer, found = self._read_report()
        if found is None:
            return answer
        if self._session:
            self._session.cancel()
        with self._report_lock:
            self._session, self._usage = found, None
            self._saved = self._document = self._other = self._failure = None
            self._solved = {}
            self._engine.forget()  # It was about this PC.
            self._hide_names = False
        return answer

    def _read_report(self) -> tuple[dict, received.Received | None]:
        chosen = ask_file(self._folder, "html")
        if chosen is None:
            return {"ok": True, "changed": False}, None
        try:
            return {"ok": True, "changed": True}, received.read(Path(chosen))
        except received.NotAReport as error:
            texts = i18n.load(self._language, technician=True)
            return {"ok": False, "reason": texts[error.key]}, None
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}, None

    def _owner(self) -> identity.Identity:
        session = self._session
        return session.who if isinstance(session, received.Received) else super()._owner()

    def _result(self) -> dict:
        session = self._current()
        arrived = isinstance(session, received.Received)
        return super()._result() | {
            "case": documents.number(session.result),
            "date": f"{session.result.finished_at:%Y-%m-%d %H:%M}",
            "received": arrived,
            "nameless": arrived and session.who.hidden,  # They cannot be shown again.
        }

    @app.reported
    def compare_with(self) -> dict:
        """Choose the report of an earlier or a later scan of the same PC."""
        self._current()
        answer, found = self._read_report()
        if found is not None:
            self._other = found
        return answer

    @app.reported
    def preview(self, options: dict | None = None) -> str:
        """The same document that ``save_document`` writes, as a page. Empty if it needs a file."""
        kind, form = self._chosen_document(options)
        if kind == "pc":
            return self._report(self._current().result)
        if kind == "compare" and self._other is None:
            return ""
        text, suffix = self._write(kind, form, options)
        return text if suffix == ".html" else documents.as_page(text, self._language)

    @app.reported
    def save_document(self, options: dict | None = None) -> dict:
        kind, form = self._chosen_document(options)
        if kind == "pc":
            return self.save_report()
        text, suffix = self._write(kind, form, options)
        session = self._current()
        try:
            who = documents.file_owner(kind, self._identity())
            path = report.save(text, session.result, self._folder, who, kind, suffix)
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        self._document = path
        return {"ok": True, "name": path.name, "folder": str(path.parent)}

    @app.reported
    def document_text(self, options: dict | None = None) -> str:
        """The document itself, to paste it. Only the one without names is offered like this."""
        return self._write("ai", "md", options)[0]

    @app.reported
    def ticket(self, options: dict | None = None) -> str:
        """Short text to paste in a ticket."""
        return documents.ticket(self._case(options), i18n.load(self._language, technician=True))

    def _chosen_document(self, options: dict | None) -> tuple[str, str]:
        kind, form = (options or {}).get("kind", "pc"), (options or {}).get("format", "html")
        if kind not in documents.KINDS or form not in documents.FORMATS:
            raise ValueError("Unknown document")
        return kind, form

    def _write(self, kind: str, form: str, options: dict | None) -> tuple[str, str]:
        texts = i18n.load(self._language, technician=True)
        found = self._changes() if kind == "compare" else None
        return documents.write(kind, form, self._case(options), texts, self._language, found)

    def _case(self, options: dict | None) -> documents.Case:
        options, session = options or {}, self._current()
        here = not isinstance(session, received.Received)
        number, notes = str(options.get("case", "")), str(options.get("notes", ""))
        wanted = here and options.get("sheet") is True and options.get("kind") == "technical"
        return documents.Case(
            session.result,
            self._explanation(),
            self._identity(),
            self._evidence(),
            details.names_of(self._owner()) | (_names_here() if here else set()),
            crash.system() if here else "",
            self._read_sheet().facts if wanted else [],
            " ".join(number.split())[: documents.LONGEST_CASE],
            notes[: documents.LONGEST_NOTES],
            self._applied() if here else [],
        )

    def _applied(self) -> list[tuple[str, str, str]] | None:
        """What CruzDiag changed on this PC and is still changed, also before this scan."""
        entries = self._history()
        if entries is None:
            return None
        found = []
        for entry in entries[::-1]:
            first, last = entry.first, entry.last
            if first.fix in fixes.FIXES and last.outcome != "undone" and _did_something(entry):
                end = first.outcome if last.outcome == "failed" else last.outcome
                found.append((first.fix, f"{first.at:%Y-%m-%d %H:%M}", end))
        return found

    def _changes(self) -> changes.Changes:
        session, other = self._current(), self._other
        if other is None:
            raise RuntimeError("There is nothing to compare with")
        causes = cause.causes(other.result, events.when(other.facts))
        found = changes.compare(
            changes.Scan(session.result, self._explanation().causes, self._owner()),
            changes.Scan(other.result, causes, other.who),
        )
        if self._hide_names:
            found = replace(found, after=replace(found.after, who=found.after.who.without_names()))
        return found

    def _report(self, result: scan.ScanResult) -> str:
        texts = i18n.load(self._language, technician=True)
        heading = last_report.heading(result.symptom, texts)
        who, language = self._identity(), self._language
        return report.render(result, texts, language, who, heading, self._evidence())

    def _was_saved(self, result: scan.ScanResult) -> None:
        self._document = None
        last_report.remember(result, self._saved, self._path.parent)

    def _newest(self) -> Path | None:
        return self._document or self._saved

    @app.reported
    def set_solutions(self, choice: str) -> dict:
        """Turn the solutions on or off, or only practice with them."""
        if choice not in settings.SOLUTIONS:
            return {"ok": False, "reason": "Unknown choice"}
        self._engine.forget()  # What was shown said something else.
        settings.choose(self._settings, "solutions", choice)
        return self._save_settings()

    def _mode_now(self) -> str:
        """On, practice or off. Another open CruzDiag may have changed it."""
        settings.follow(self._settings, self._path, "solutions")
        return self._settings.solutions

    @app.reported
    def solutions(self) -> dict:
        """The causes of this scan that have a solution, and how it ended if it was used."""
        session = self._current()
        if self._mode_now() == "off" or isinstance(session, received.Received):
            return {}
        keys = [root.key for root in self._explanation().causes if root.key in fixes.FIXES]
        started = {c.name: c.values for c in session.result.checks if c.status == "ok"}
        if started.get("startup", {}).get("n", 0) >= explain.MANY_STARTUP:
            keys.append("startup")
        return {key: self._solved.get(key, "") for key in keys}

    @app.reported
    def prepare_solution(self, cause: str, chosen: list[str] | None = None) -> dict:
        """What would change, without changing it. ``chosen`` are programs or places."""
        if cause not in self.solutions():
            raise ValueError("This scan has no such solution")
        return self._prepare(cause, chosen)

    @app.reported
    def prepare_cleaning(self, chosen: list[str] | None = None) -> dict:
        """The only solution that also opens without a scan. It is always about this PC."""
        if self._mode_now() == "off":
            raise ValueError("The solutions are off")
        return self._prepare("windows_disk", chosen)

    def _prepare(self, cause: str, chosen: list[str] | None) -> dict:
        if chosen is None and fixes.FIXES[cause].choices:
            return self._choices(cause)
        limits = settings.limits(self._settings)
        return self._prepared(lambda: self._engine.prepare(cause, chosen or (), limits))

    def _choices(self, cause: str) -> dict:
        self._need_consent()
        try:
            found = fixes.FIXES[cause].choices()
        except (Skipped, Refused):
            return {"ok": False, "reason": self._text("solve.not_checked")}
        is_open = {c.target: c.shown for c in found if c.kind == "close"}
        return {
            "ok": True,
            "programs": [
                {
                    "id": c.target,
                    "name": c.shown,
                    "admin": fixing.needs_admin(c),
                    "group": places.PLACES[c.target].group if c.kind == "clean" else "",
                    "tab": _tab(c.target, PLACE_TABS) if c.kind == "clean" else "",
                    "size": fixing.size(c.before) if c.kind == "clean" else None,
                    "mb": c.before if c.kind == "clean" else 0,
                    "open": is_open.get(c.target, ""),
                }
                for c in found
                if c.kind != "close"
            ],
            "is_admin": admin.is_admin(),
        }

    @app.reported
    def prepare_undo(self, number: str) -> dict:
        return self._prepared(lambda: self._engine.prepare_undo(number))

    def _prepared(self, prepare: Callable[[], engine.Plan]) -> dict:
        self._need_consent()
        try:
            plan = prepare()
        except engine.NotNow as error:
            return {"ok": False, "reason": self._text(error.key)}
        except Refused as error:
            return {"ok": False, "reason": self._refused(str(error))}
        mode = self._mode_now()
        self._shown = plan.token, mode, bool(plan.of)
        return {
            "ok": True,
            "token": plan.token,
            "fix": plan.fix.cause,
            "check": plan.fix.step.name,
            "undo": bool(plan.of),
            "undoable": plan.undoable,
            "lost": plan.lost,
            "one_by_one": plan.fix.one_by_one and not plan.of and len(plan.changes) > 1,
            "changes": [fixing.describe(change) for change in plan.changes],
            "practice": mode == "practice",
            "needs_admin": plan.admin and not admin.is_admin(),
            "disk_unknown": plan.disk_unknown,
            "is_admin": admin.is_admin(),
        }

    @app.reported
    def apply_solution(self, token: str) -> dict:
        """Only what was shown last, and only after the technician confirmed it."""
        self._need_consent()
        mode, limits = self._mode_now(), settings.limits(self._settings)
        shown, before, undo = self._shown
        # It is done as it was shown. An undo is the same with the solutions on or off.
        changed = mode != before and (not undo or "practice" in (mode, before))
        if token != shown or changed or (mode == "off" and not undo):
            self._engine.forget()
            return {"ok": False, "reason": self._text("solve.look_again")}
        crash.doing("solution")
        try:
            done = self._engine.apply(token, mode == "practice", limits)
        except engine.NotNow as error:
            return {"ok": False, "reason": self._text(error.key)}
        finally:
            crash.doing("")
        entry = next((e for e in self._history() or () if e.first.id == done.id), None)
        if entry and self._session and not isinstance(self._session, received.Received):
            self._solved[entry.first.fix] = done.result
        why = self._text(done.key) if done.key else self._refused(done.reason)
        return {
            "ok": True,
            "result": done.result,
            "check": asdict(done.check) if done.check else None,
            "reason": why if done.result == "failed" else "",
            "made": done.made,
            "stopped": done.stopped,
            "recovered": _amount(done.recovered),
            "free": done.free and [*map(fixing.size, done.free)],
            "warning": "" if done.written else self._text("solve.not_noted"),
            "undo": done.id if entry and engine.can_undo(entry) else "",
        }

    @app.reported
    def solution_step(self) -> int:
        """The step that is running, from 1 to 7."""
        return self._engine.step

    @app.reported
    def history(self) -> list[dict]:
        """Every solution that was used on this PC, the newest first."""
        return self._operations(self._engine.journal.entries())

    @app.reported
    def keep_unfinished(self, attempt: str) -> dict:
        """Leave as it is what was half done."""
        try:
            self._engine.keep(attempt)
        except engine.NotNow as error:
            return {"ok": False, "reason": self._text(error.key)}
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}

    def _history(self) -> list[engine.Entry] | None:
        """None if Windows does not let it be read. Home and the result must open anyway."""
        try:
            return self._engine.journal.entries()
        except OSError as error:
            crash.log.warning("history not read: %s", storage.kind(error))
            return None

    def _unfinished(self) -> list[engine.Entry]:
        return [entry for entry in self._history() or () if entry.last.outcome == "unfinished"]

    def _operations(self, entries: list[engine.Entry]) -> list[dict]:
        return [
            {
                "id": entry.first.id,
                "attempt": entry.last.id,  # The one that was cut may be an undo.
                "fix": entry.first.fix,
                "date": f"{entry.first.at:%Y-%m-%d %H:%M}",
                "outcome": entry.last.outcome,
                "undo_date": f"{entry.last.at:%Y-%m-%d %H:%M}" if entry.last.of else "",
                "changes": [fixing.describe(change) for change in entry.first.changes],
                "made": entry.first.made,
                "recovered": _amount(entry.first.recovered),
                "undoable": engine.can_undo(entry),
                "replaced": entry.replaced and entry.last.outcome not in ("undone", "partly"),
            }
            for entry in entries
            if entry.first.fix in fixes.FIXES
        ]

    def _text(self, key: str) -> str:
        return i18n.load(self._language, technician=True)[key]

    def _refused(self, reason: str) -> str:
        """The words of Windows, or that it gave none."""
        if not reason:
            return self._text("solve.windows_no")
        return self._text("solve.windows_said").format(reason=reason)

    @app.reported
    def options(self) -> dict:
        """What Settings shows, besides the language and the theme."""
        self._mode_now()
        return {
            "folder": str(self._folder),
            "default_folder": not self._settings.reports_folder,
            "limits": asdict(settings.limits(self._settings)),
            "servers": self._settings.dns_servers,
            "sites": self._settings.test_sites,
            "max_servers": settings.MAX_SERVERS,
            "max_sites": settings.MAX_SITES,
            "solutions": self._settings.solutions,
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

    @app.reported
    def export_settings(self) -> dict:
        """Save the options in a file, to use them on another PC."""
        stem = f"CruzDiag-settings-{date.today():%Y-%m-%d}"
        try:
            path = storage.save_new(settings.export(self._settings), self._folder, stem, ".json")
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True, "path": str(path)}

    @app.reported
    def import_settings(self) -> dict:
        chosen = ask_file(self._folder, "json")
        if chosen is None:
            return {"ok": True, "changed": False}
        try:
            settings.take(self._settings, Path(chosen))
        except OSError as error:
            return {"ok": False, "import_error": crash.reason(error)}
        except ValueError:
            texts = i18n.load(self._language, technician=True)
            return {"ok": False, "import_error": texts["options.not_settings"]}
        self._language, self._theme = self._settings.language, self._settings.theme
        self._saved = None  # The next report may be in another language.
        chosen_now = {"language": self._language, "theme": self._theme}
        return {"changed": True, **chosen_now, **self._save_settings()}

    @app.reported
    def look_for_updates(self) -> dict:
        """Only when the technician asks. It downloads nothing."""
        return dict(zip(("answer", "version"), releases.look(), strict=True))

    @app.reported
    def open_releases(self) -> dict:
        try:
            os.startfile(releases.PAGE)
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}


def _amount(size: int | None) -> tuple[str, dict] | None:
    return None if size is None else fixing.size(size)


def _did_something(entry: engine.Entry) -> bool:
    """Windows may refuse the first change, or say no and make it later. So it is asked."""
    first = entry.first
    if first.outcome != "failed" or first.made != [] or first.recovered:
        return True
    try:
        return any(
            fixing.valid(change) and fixing.read(change) == change.after for change in first.to_undo
        )
    except Refused:
        return True  # Not known. The report says that it failed.


def _names_here() -> set[str]:
    """Other names of this PC and its user, like the one of the folder of the user."""
    return details.names_of(
        identity.Identity(os.environ.get("COMPUTERNAME", ""), os.environ.get("USERNAME", ""))
    ) | details.names_of(identity.Identity(user=Path.home().name))


def open_window(path: Path) -> int:
    current, _ = settings.load(path)
    folder = settings.reports_folder(current)
    return app.run(lambda crashes: TechApi(path, folder, crashes=crashes), current.language)
