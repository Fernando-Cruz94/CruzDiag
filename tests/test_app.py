import functools
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from cruzdiag import app, i18n, scan
from cruzdiag.model import Check, Context, Step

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
        api.start_scan("no_internet", "quick")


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


def test_what_windows_does_not_open_gives_a_reason(api, monkeypatch):
    def denied(target):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(app.os, "startfile", denied)
    for answer in (api.open_folder(), api.open_crashes()):
        assert not answer["ok"] and "Permission denied" in answer["reason"]


def test_a_problem_that_cannot_be_saved_gives_a_reason(api):
    scanned(api)
    api._folder.write_text("a file, not a folder")
    answer = api.save_problem()
    assert not answer["ok"] and answer["reason"]


def test_the_window_cannot_ask_for_something_unknown(api):
    api.accept()
    assert not api.set_language("xx")["ok"]
    assert api.boot()["language"] == "en"
    with pytest.raises(ValueError):
        api.start_scan("other", "quick")
    with pytest.raises(ValueError):
        api.start_scan("slow_pc", "deep")
    with pytest.raises(ValueError):
        api.ask_permission("other")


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
        "ask_permission",
        "progress",
        "cancel_scan",
        "result",
        "save_report",
        "hide_names",
        "open_folder",
        "send_email",
        "window_failed",
        "crash_reports",
        "problem_text",
        "save_problem",
        "open_crashes",
        "open_notices",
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


@pytest.mark.parametrize("language", ("en", "es"))
@pytest.mark.parametrize("blocked", (False, True))
def test_a_failure_before_the_window_opens_is_explained(tmp_path, monkeypatch, language, blocked):
    """The last way to say it: nothing else is on screen."""
    if blocked:
        (tmp_path / "crashes").write_text("a file, so the crash report cannot be written")
    shown = []

    def broken(api):
        raise ValueError("bug")

    user32 = SimpleNamespace(MessageBoxW=lambda *values: shown.append(values))
    monkeypatch.setattr(app.ctypes, "windll", SimpleNamespace(user32=user32))
    monkeypatch.setattr(app, "has_webview2", lambda: True)
    monkeypatch.setattr(app, "create_window", broken)
    monkeypatch.setattr(app.crash, "default_folder", lambda: tmp_path)
    make = functools.partial(app.Api, tmp_path / "settings.json", tmp_path)
    assert app.run(lambda crashes: make(crashes=crashes), language) == 1
    ((_, text, title, icon),) = shown
    texts = i18n.load(language)
    assert (title, icon) == (texts["failure.title"], app.ERROR_ICON)
    assert texts["failure.lead"] in text and "ValueError" in text and texts["where.start"] in text
    assert (texts["failure.not_written"].split("{")[0] in text) is blocked


@pytest.mark.parametrize(("renderer", "found"), [("edgechromium", True), ("mshtml", False)])
def test_only_webview2_can_show_the_window(monkeypatch, renderer, found):
    monkeypatch.setattr(app, "initialize", lambda: SimpleNamespace(renderer=renderer))
    assert app.has_webview2() is found


def test_the_licenses_open_in_the_notepad(api, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(app.subprocess, "Popen", opened.append)
    path = tmp_path / "notices.txt"
    monkeypatch.setattr(app, "notices", lambda: path)
    assert api.open_notices() == {"ok": False, "reason": "notices.txt"} and not opened
    path.write_text("Licenses", "utf-8")
    assert api.open_notices() == {"ok": True}
    ((program, shown),) = opened
    assert Path(program) == app.windows.SYSTEM / "notepad.exe" and shown == str(path)


def test_the_folder_opens_with_the_explorer_of_windows(api, monkeypatch):
    """With only its name, an "explorer.exe" next to CruzDiag would open instead."""
    opened = []
    scanned(api)
    api.save_report()
    monkeypatch.setattr(app.subprocess, "Popen", opened.append)
    assert api.open_folder() == {"ok": True}
    ((program, _),) = opened
    assert Path(program) == app.windows.HOME / "explorer.exe" and Path(program).is_file()


def test_the_folder_of_windows_does_not_come_from_a_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path))
    assert app.windows._home() == app.windows.HOME != tmp_path


def test_libraries_and_modules_come_only_from_windows(tmp_path, monkeypatch):
    """One left next to CruzDiag, or in the documents of the user, must never be used."""
    for path in sorted(Path(app.__file__).parent.glob("*.py")):
        for name in re.findall(r"""WinDLL\(\s*["'](\w+)""", path.read_text("utf-8")):
            assert name == "kernel32", path.name  # Windows always takes this one from itself.
    monkeypatch.setenv("PSModulePath", str(tmp_path))
    query = "@{ path = $env:PSModulePath } | ConvertTo-Json"
    found = Path(app.windows.read(Context(), "modules", query, dict)["path"])
    assert found == app.windows.SYSTEM / "WindowsPowerShell" / "v1.0" / "Modules"


def test_no_program_is_opened_only_by_its_name():
    """Every ".exe" in the code goes after a folder, except when its name is only compared."""
    allowed = {'if name.lower() == "powershell.exe" or (', 'SFC = "sfc.exe"'}
    for path in sorted(Path(app.__file__).parent.glob("*.py")):
        for line in map(str.strip, path.read_text("utf-8").splitlines()):
            if re.search(r"""["'][\w-]+\.exe["']""", line) and line not in allowed:
                assert re.search(r"""/ ["'][\w-]+\.exe|name\.lower\(\) == |with_name""", line), line
