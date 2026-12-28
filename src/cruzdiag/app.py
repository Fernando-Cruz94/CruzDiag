"""Client window: shows the interface and answers its requests.

The window of the technician (``tech.py``) starts from here and adds its own methods.
"""

import argparse
import ctypes
import functools
import inspect
import os
import re
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from urllib.parse import quote

import webview
from webview.guilib import initialize

from cruzdiag import (
    __version__,
    admin,
    crash,
    details,
    full,
    i18n,
    identity,
    report,
    scan,
    settings,
    storage,
    windows,
)
from cruzdiag.model import Limits, Step

SUPPORT_EMAIL = "fernando@cruztechsupport.com"
WEBVIEW2_PAGE = "https://developer.microsoft.com/microsoft-edge/webview2"
# Without the .exe, Python opens the window again.
WINDOW = "import sys; from cruzdiag import app; sys.exit(app.main())"
WARNING_ICON, ERROR_ICON = 0x30, 0x10  # Values of MessageBoxW.


def email_link(subject: str, body: str) -> str:
    return f"mailto:{SUPPORT_EMAIL}?subject={quote(subject)}&body={quote(body)}"


def reported(method):
    """Write a crash report when a method of the window fails; the window still sees the error."""

    @functools.wraps(method)
    def call(self, *args):
        try:
            return method(self, *args)
        except Exception as error:
            self._failure = self._crashes.record(error, "window")
            self._unseen = True
            raise

    # pywebview reads the parameters from here.
    call.__signature__ = inspect.signature(method)
    return call


def close_if(opened: bool) -> bool:
    """Close this window when another one took its place."""
    if opened:  # A moment later, so this answer still finds its window.
        threading.Timer(0.5, webview.windows[0].destroy).start()
    return opened


class Api:
    """Methods the interface can call. Names starting with ``_`` stay private."""

    _page = "client.html"
    _technician = False  # True adds the texts of the technician.

    def __init__(
        self,
        settings_path: Path,
        reports_folder: Path,
        language: str | None = None,
        theme: str | None = None,
        crashes: crash.CrashLog | None = None,
        chosen: tuple[str, str] = ("", "quick"),
    ) -> None:
        # Settings, logs and crash reports share the user's folder.
        self._crashes = crashes or crash.CrashLog(settings_path.parent)
        self._failure: crash.Problem | None = None  # What stopped the window, if anything.
        self._unseen = False  # True until the window asks for that failure.
        self._closed = False  # True when the last window ended without closing.
        self._ready = False
        self._path = settings_path
        self._folder = reports_folder
        self._settings, self._restored = settings.load(settings_path)
        # Command line options win over the saved settings and are not saved.
        self._language = language or self._settings.language
        self._theme = theme or self._settings.theme
        self._chosen = chosen  # Symptom and mode, when the window opens again for the permission.
        self._session: scan.ScanSession | None = None
        self._saved: Path | None = None
        self._who: identity.Identity | None = None  # Read after the consent, only once.
        self._hide_names = False
        self._report_lock = threading.Lock()

    @reported
    def boot(self) -> dict:
        answer = {
            "version": __version__,
            "language": self._language,
            "theme": self._theme,
            "accepted": self._settings.agreed,
            "restored": self._restored,
            "closed": self._closed,
            "email": SUPPORT_EMAIL,
            "languages": i18n.LANGUAGES,
            "texts": {code: i18n.load(code, self._technician) for code in i18n.LANGUAGES},
            "estimates": {name: scan.estimate_seconds(name) for name in scan.PLANS},
            "full_seconds": scan.seconds(full.EVERY),
            "admin": admin.is_admin(),
            "chosen": dict(zip(("symptom", "mode"), self._chosen, strict=True)),
        }
        self._ready = True
        return answer

    @reported
    def set_language(self, language: str) -> dict:
        if language not in i18n.LANGUAGES:
            return {"ok": False, "reason": "Unknown language"}
        self._language = language
        self._settings.language = language
        self._saved = None  # The next report is written in the new language.
        return self._save_settings()

    @reported
    def accept(self) -> dict:
        self._settings.agree()
        return self._save_settings()

    @reported
    def start_scan(self, symptom: str, mode: str) -> dict:
        """The Full mode does every check, whatever the symptom is."""
        if symptom not in scan.PLANS or mode not in full.MODES:
            raise ValueError("Unknown symptom or mode")
        return self._start(symptom, full.EVERY if mode == "full" else None, mode=mode)

    @reported
    def ask_permission(self, symptom: str) -> bool:
        """Windows asks for the administrator permission. If it is given, this window closes."""
        self._need_consent()
        if symptom not in scan.PLANS:
            raise ValueError("Unknown symptom")
        options = ["--symptom", symptom, "--mode", "full"]
        options += ["--lang", self._language, "--theme", self._theme]
        return close_if(admin.open_again(WINDOW, options))

    def _start(
        self,
        symptom: str,
        steps: Sequence[Step] | None = None,
        limits: Limits | None = None,
        mode: str = "quick",
    ) -> dict:
        self._need_consent()
        if self._session:
            self._session.cancel()
        with self._report_lock:
            self._saved = self._failure = None
            self._session = scan.ScanSession(symptom, steps, self._crashes.record, limits, mode)
            return self._state()

    def _need_consent(self) -> None:
        if not self._settings.agreed:
            raise PermissionError("Consent is required before reading this PC")

    @reported
    def progress(self) -> dict:
        return self._state()

    def _state(self) -> dict:
        """How the scan goes. The technician window adds the results so far."""
        return self._current().progress()

    @reported
    def cancel_scan(self) -> dict:
        self._current().cancel()
        return self.result()

    @reported
    def result(self) -> dict:
        return self._result()

    def _result(self) -> dict:
        """What the window shows after a scan. The technician window adds more."""
        return self._current().result.to_dict() | {
            "identity": asdict(self._identity()),
            "details": details.sections(self._evidence()),
        }

    def _evidence(self) -> dict:
        """The lists of the report. If the names are hidden, they are not in any list either."""
        names = details.names_of(self._owner()) if self._hide_names else set()
        return details.collect(self._current().facts, names)

    def _owner(self) -> identity.Identity:
        """The PC of the scan, with its names."""
        self._need_consent()
        if self._who is None:
            self._who = identity.read()
        return self._who

    def _identity(self) -> identity.Identity:
        who = self._owner()
        return who.without_names() if self._hide_names else who

    @reported
    def hide_names(self, hide: bool) -> dict:
        """Hide or show the names of the PC and the user, on screen and in the next report."""
        with self._report_lock:
            if self._hide_names != bool(hide):
                self._hide_names = bool(hide)
                self._saved = None  # The next one is another file.
        return asdict(self._identity())

    @reported
    def save_report(self) -> dict:
        """Save once per scan; later calls return the same file."""
        with self._report_lock:
            return self._save_report()

    def _save_report(self) -> dict:
        try:
            if self._saved is None or not self._saved.exists():
                if self._current().progress()["running"]:
                    return {"ok": False, "reason": i18n.load(self._language)["scanning.title"]}
                result = self._current().result
                self._saved = report.save(
                    self._report(result), result, self._folder, self._identity()
                )
                self._was_saved(result)
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True, "name": self._saved.name, "folder": str(self._saved.parent)}

    def _report(self, result: scan.ScanResult) -> str:
        texts = i18n.load(self._language)
        return report.render(
            result, texts, self._language, self._identity(), evidence=self._evidence()
        )

    def _was_saved(self, result: scan.ScanResult) -> None:
        """The technician window remembers it for Home."""

    @reported
    def open_folder(self) -> dict:
        try:
            newest = self._newest()
            if newest and newest.exists():
                subprocess.Popen([str(windows.HOME / "explorer.exe"), f"/select,{newest}"])
            else:
                self._folder.mkdir(parents=True, exist_ok=True)
                os.startfile(self._folder)
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}

    def _newest(self) -> Path | None:
        """The last file that was saved. The technician window has more kinds."""
        return self._saved

    @reported
    def send_email(self) -> dict:
        """Save the report and open the mail program. Nothing is sent from here."""
        saved = self.save_report()
        if not saved["ok"]:
            return saved
        texts = i18n.load(self._language)
        body = texts["email.body"].format(file=saved["name"])
        who = self._identity()
        names = ", ".join(filter(None, (who.pc, who.user)))
        subject = texts["email.subject"] + (f": {names}" if names else "")
        try:
            os.startfile(email_link(subject, body))
            opened = True
        except OSError:
            opened = False
        self.open_folder()
        return {**saved, "opened": opened}

    def window_failed(
        self,
        name: str,
        message: str,
        line: str,
        trace: list[str] | None = None,
        screen: str = "",
    ) -> list[dict]:
        """The window stopped. Report it, unless the error came from one of these methods."""
        screen = screen if isinstance(screen, str) else ""
        if self._unseen:
            self._crashes.seen_in(self._failure, screen)
        else:
            kind = (
                name
                if name
                in {
                    "Error",
                    "TypeError",
                    "ReferenceError",
                    "RangeError",
                    "SyntaxError",
                    "URIError",
                    "EvalError",
                }
                else "Error"
            )
            ours = re.compile(r"(?:common|client|tech)\.js:\d+(?: [\w.$<>]{1,80})?")
            calls = trace if isinstance(trace, list) else []
            calls = [call for call in calls if isinstance(call, str) and ours.fullmatch(call)]
            place = line if ours.fullmatch(line) else ""
            self._failure = self._crashes.add(
                kind, "window", message, place, trace=calls, screen=screen
            )
        self._unseen = False
        if not self._ready:  # The window has no texts yet, so it cannot explain it.
            show_message(self._failure, self._language)
        return [asdict(self._failure)]

    def crash_reports(self) -> list[dict]:
        """Every crash report of this PC, also the ones of other days."""
        return [asdict(problem) for problem in self._crashes.all()]

    def problem_text(self, every: bool = False) -> str:
        """What failed now, or every report and the end of the log."""
        texts = i18n.load(self._language, self._technician)
        if not every:
            return crash.as_text(self._problems(), texts)
        log = crash.log_end(self._crashes.folder.parent)
        parts = [crash.as_text(self._crashes.all(), texts)]
        parts += ["\n".join([f"{texts['failure.log']}:", *log]) + "\n"] if log else []
        return "\n".join(parts)

    def save_problem(self, every: bool = False) -> dict:
        """Save a readable copy next to the reports."""
        stem = f"CruzDiag-problem-{datetime.now():%Y-%m-%d-%H%M%S}"
        try:
            path = storage.save_new(self.problem_text(every), self._folder, stem, ".txt")
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True, "name": path.name, "folder": str(path.parent)}

    def open_crashes(self) -> dict:
        try:
            os.startfile(self._crashes.folder)
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}

    @reported
    def open_notices(self) -> dict:
        """The licenses of the libraries, in the Notepad."""
        path = notices()
        if not path.is_file():
            return {"ok": False, "reason": path.name}
        try:
            subprocess.Popen([str(windows.SYSTEM / "notepad.exe"), str(path)])
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}

    def _problems(self) -> list[crash.Problem]:
        return [self._failure] if self._failure else self._current().result.problems

    def _current(self) -> scan.ScanSession:
        if self._session is None:
            raise RuntimeError("No scan has been started")
        return self._session

    def _save_settings(self) -> dict:
        try:
            settings.save(self._settings, self._path)
        except OSError as error:
            return {"ok": False, "reason": crash.reason(error)}
        return {"ok": True}


def notices() -> Path:
    """The .exe has it inside. Without the .exe, it is the one of the project."""
    inside = Path(str(files("cruzdiag").joinpath("THIRD_PARTY_NOTICES.txt")))
    return inside if inside.is_file() else Path(__file__).parents[2] / "THIRD_PARTY_NOTICES.md"


def show_message(problem: crash.Problem, language: str) -> None:
    """Plain Windows message, for when the window itself cannot explain the failure."""
    texts = i18n.load(language)
    parts = (
        texts["failure.lead"],
        crash.as_text([problem], texts),
        texts["failure.not_written"].format(reason=problem.write_error)
        if problem.write_error
        else "",
    )
    message_box(texts["failure.title"], "\n\n".join(filter(None, parts)), ERROR_ICON)


def message_box(title: str, text: str, icon: int) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, title, icon)


def has_webview2() -> bool:
    """Without WebView2, pywebview would use Internet Explorer, which cannot show the pages."""
    return initialize().renderer == "edgechromium"


def background(theme: str) -> str:
    """Color of the window before the page is ready. ``tokens.css`` is the only place with it."""
    tokens = files("cruzdiag").joinpath("ui", "tokens.css").read_text("utf-8")
    return re.search(rf'"{theme}"\]\s*{{\s*--bg:\s*(#\w{{6}})', tokens)[1]


def create_window(api: Api) -> webview.Window:
    page = Path(str(files("cruzdiag").joinpath("ui", api._page)))
    return webview.create_window(
        "CruzDiag",
        page.as_uri(),
        js_api=api,
        width=1060,
        height=730,
        min_size=(900, 600),
        background_color=background(api._theme),
        text_select=True,
    )


def run(make_api: Callable[[crash.CrashLog], Api], language: str) -> int:
    """Open the window and wait until it closes. ``language`` is for a failure before that."""
    crashes = crash.CrashLog(crash.default_folder())
    crash.watch_threads(crashes)
    session = None
    try:
        api = make_api(crashes)
        if not has_webview2():
            crash.log.warning("WebView2 is missing")
            texts = i18n.load(api._language)
            text = texts["start.no_webview2"].format(page=WEBVIEW2_PAGE)
            message_box(texts["start.no_webview2_title"], text, WARNING_ICON)
            return 1
        api._closed = crash.find_closed(crashes) > 0
        session = crash.Session(crash.default_folder())
        # Also when Windows shuts down or the person signs out: that is not a failure.
        create_window(api).events.closing += session.end
        webview.start()
    except Exception as error:
        show_message(crashes.record(error, "start"), language)
        return 1
    finally:
        if session:
            session.end()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="cruzdiag")
    parser.add_argument("--lang", choices=i18n.LANGUAGES)
    parser.add_argument("--theme", choices=settings.THEMES)
    parser.add_argument("--symptom", choices=scan.PLANS, default="")
    parser.add_argument("--mode", choices=full.MODES, default="quick")
    options = parser.parse_args()
    crash.start_log(crash.default_folder())
    return run(
        lambda crashes: Api(
            settings.default_path(),
            settings.default_reports_folder(),
            options.lang,
            options.theme,
            crashes,
            (options.symptom, options.mode),
        ),
        options.lang or i18n.DEFAULT_LANGUAGE,
    )
