import sys
from urllib.parse import parse_qs, urlparse

import pytest

from cruzdiag import app, scan
from cruzdiag.model import Check, Step

STEPS = (Step("adapter", lambda context: Check("adapter", "connected", "ok"), 1, 5),)


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(app.os, "startfile", lambda target: None)
    monkeypatch.setattr(app.subprocess, "Popen", lambda command: None)
    return app.Api(tmp_path / "settings.json", tmp_path / "reports")


def scanned(api):
    api.accept()
    api._session = scan.ScanSession("no_internet", STEPS)
    api._session.wait()
    return api


def test_scan_needs_consent(api):
    with pytest.raises(PermissionError):
        api.start_scan("no_internet")


def test_command_line_wins_and_is_not_saved(tmp_path):
    path = tmp_path / "settings.json"
    api = app.Api(path, tmp_path, language="es", theme="light")
    api.accept()
    assert (api.boot()["language"], api.boot()["theme"]) == ("es", "light")
    assert app.Api(path, tmp_path).boot()["language"] == "en"


def test_language_choice_is_remembered(api):
    api.set_language("es")
    assert app.Api(api._path, api._folder).boot()["language"] == "es"


def test_report_is_saved_once_per_scan(api):
    scanned(api)
    assert api.save_report() == api.save_report()
    assert len(list(api._folder.iterdir())) == 1


def test_after_changing_the_language_the_report_is_saved_again(api):
    scanned(api)
    first = api.save_report()
    api.set_language("es")
    second = api.save_report()
    assert first["name"] != second["name"]
    assert "Adaptador de red" in (api._folder / second["name"]).read_text("utf-8")


def test_the_reports_folder_opens_even_before_the_first_report(api):
    assert not api._folder.exists()
    assert api.open_folder()["ok"] and api._folder.is_dir()


def test_save_error_gives_a_reason(api):
    scanned(api)
    api._folder.write_text("a file, not a folder")
    answer = api.save_report()
    assert not answer["ok"] and answer["reason"]


def test_email_link_has_address_subject_and_body():
    link = urlparse(app.email_link("CruzDiag report", "Line 1\nFile & more"))
    query = parse_qs(link.query)
    assert link.path == "fernando@cruztechsupport.com"
    assert query == {"subject": ["CruzDiag report"], "body": ["Line 1\nFile & more"]}


def test_without_a_mail_program_it_says_so(api, monkeypatch):
    scanned(api)

    def no_program(target):
        raise OSError("No application is associated")

    monkeypatch.setattr(app.os, "startfile", no_program)
    answer = api.send_email()
    assert answer["ok"] and not answer["opened"]


def test_interface_only_sees_public_methods(api):
    public = {name for name in vars(app.Api) if not name.startswith("_")}
    assert public == {
        "boot",
        "set_language",
        "accept",
        "start_scan",
        "progress",
        "cancel_scan",
        "result",
        "save_report",
        "open_folder",
        "send_email",
        "window_failed",
        "problem_text",
        "save_problem",
        "open_crashes",
    }


@pytest.mark.parametrize("language", ("en", "es"))
def test_without_webview2_a_windows_message_explains_it(tmp_path, monkeypatch, language):
    shown = []
    monkeypatch.setattr(app, "has_webview2", lambda: False)
    monkeypatch.setattr(app, "create_window", lambda api: pytest.fail("It cannot open"))
    monkeypatch.setattr(app, "message_box", lambda title, text, icon: shown.append(text))
    monkeypatch.setattr(app.crash, "start_log", lambda folder: None)
    monkeypatch.setattr(app.crash, "default_folder", lambda: tmp_path)
    monkeypatch.setattr(app.settings, "default_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(sys, "argv", ["cruzdiag", "--lang", language])
    assert app.main() == 1
    assert len(shown) == 1 and app.WEBVIEW2_PAGE in shown[0]
    assert not (tmp_path / "crashes").exists()  # It is not a failure of CruzDiag.
