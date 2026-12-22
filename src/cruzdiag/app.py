"""Client window: shows the interface and answers its requests."""

import argparse
import os
import subprocess
from importlib.resources import files
from pathlib import Path
from urllib.parse import quote

import webview
from platformdirs import user_documents_path

from cruzdiag import __version__, i18n, report, scan, settings

SUPPORT_EMAIL = "fernando@cruztechsupport.com"


def email_link(subject: str, body: str) -> str:
    return f"mailto:{SUPPORT_EMAIL}?subject={quote(subject)}&body={quote(body)}"


class Api:
    """Methods the interface can call. Names starting with ``_`` stay private."""

    def __init__(
        self,
        settings_path: Path,
        reports_folder: Path,
        language: str | None = None,
        theme: str | None = None,
    ) -> None:
        self._path = settings_path
        self._folder = reports_folder
        self._settings, self._restored = settings.load(settings_path)
        # Command line options win over the saved settings and are not saved.
        self._language = language or self._settings.language
        self._theme = theme or self._settings.theme
        self._session: scan.ScanSession | None = None
        self._saved: Path | None = None

    def boot(self) -> dict:
        return {
            "version": __version__,
            "language": self._language,
            "theme": self._theme,
            "accepted": self._settings.accepted,
            "restored": self._restored,
            "email": SUPPORT_EMAIL,
            "texts": {code: i18n.load(code) for code in i18n.LANGUAGES},
            "estimates": {name: scan.estimate_seconds(name) for name in scan.PLANS},
        }

    def set_language(self, language: str) -> dict:
        if language not in i18n.LANGUAGES:
            return {"ok": False, "reason": "Unknown language"}
        self._language = language
        self._settings.language = language
        return self._save_settings()

    def accept(self) -> dict:
        self._settings.accepted = True
        return self._save_settings()

    def start_scan(self, symptom: str) -> dict:
        if not self._settings.accepted:
            raise PermissionError("Consent is required before a scan")
        if self._session:
            self._session.cancel()
        self._saved = None
        self._session = scan.ScanSession(symptom)
        return self._session.progress()

    def progress(self) -> dict:
        return self._current().progress()

    def cancel_scan(self) -> dict:
        self._current().cancel()
        return self.result()

    def result(self) -> dict:
        return self._current().result.to_dict()

    def save_report(self) -> dict:
        """Save once per scan; later calls return the same file."""
        try:
            if self._saved is None or not self._saved.exists():
                result = self._current().result
                html = report.render(result, i18n.load(self._language), self._language)
                self._saved = report.save(html, result, self._folder)
        except OSError as error:
            return {"ok": False, "reason": error.strerror or str(error)}
        return {"ok": True, "name": self._saved.name, "folder": str(self._saved.parent)}

    def open_folder(self) -> dict:
        try:
            if self._saved and self._saved.exists():
                subprocess.Popen(["explorer.exe", f"/select,{self._saved}"])
            else:
                os.startfile(self._folder)
        except OSError as error:
            return {"ok": False, "reason": error.strerror or str(error)}
        return {"ok": True}

    def send_email(self) -> dict:
        """Save the report and open the mail program. Nothing is sent from here."""
        saved = self.save_report()
        if not saved["ok"]:
            return saved
        texts = i18n.load(self._language)
        body = texts["email.body"].format(file=saved["name"])
        try:
            os.startfile(email_link(texts["email.subject"], body))
            opened = True
        except OSError:
            opened = False
        self.open_folder()
        return {**saved, "opened": opened}

    def _current(self) -> scan.ScanSession:
        if self._session is None:
            raise RuntimeError("No scan has been started")
        return self._session

    def _save_settings(self) -> dict:
        try:
            settings.save(self._settings, self._path)
        except OSError as error:
            return {"ok": False, "reason": error.strerror or str(error)}
        return {"ok": True}


def create_window(api: Api) -> webview.Window:
    page = Path(str(files("cruzdiag").joinpath("ui", "index.html")))
    return webview.create_window(
        "CruzDiag",
        page.as_uri(),
        js_api=api,
        width=1060,
        height=730,
        min_size=(900, 600),
        background_color="#16221C" if api._theme == "dark" else "#F5F2EB",
        text_select=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="cruzdiag")
    parser.add_argument("--lang", choices=i18n.LANGUAGES)
    parser.add_argument("--theme", choices=settings.THEMES)
    options = parser.parse_args()
    api = Api(
        settings.default_path(),
        user_documents_path() / "CruzDiag",
        options.lang,
        options.theme,
    )
    create_window(api)
    webview.start()
