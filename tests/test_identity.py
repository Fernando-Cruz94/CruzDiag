"""Which PC a report is about. Every name here is invented."""

import re
from datetime import datetime
from urllib.parse import parse_qs, urlparse

import pytest
from typer.testing import CliRunner

from cruzdiag import app, cli, crash, i18n, identity, report, scan, settings, tech
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Skipped, Step

ANA = Identity("LAPTOP-ANA", "Ana", "Maker Laptop 5")
STEPS = (Step("adapter", lambda context: Check("adapter", "connected", "ok"), 1, 5),)


@pytest.fixture(params=(app.Api, tech.TechApi))
def api(request, tmp_path, monkeypatch):
    """A finished scan in each edition."""
    monkeypatch.setattr(identity, "read", lambda: ANA)
    monkeypatch.setattr(app.subprocess, "Popen", lambda command: None)
    api = request.param(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    api._session = scan.ScanSession("no_internet", STEPS)
    api._session.wait()
    return api


def saved_text(api, answer):
    return (api._folder / answer["name"]).read_text("utf-8")


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_report_and_its_file_say_which_pc_it_is(api, language):
    api.set_language(language)
    answer, texts = api.save_report(), i18n.load(language)
    assert re.fullmatch(r"CruzDiag_LAPTOP-ANA_Ana_\d{4}-\d\d-\d\d\.html", answer["name"])
    html = saved_text(api, answer)
    assert all(text in html for text in (ANA.pc, ANA.user, ANA.model, texts["identity.user"]))
    assert texts["identity.hidden"] not in html
    assert api.result()["identity"]["user"] == "Ana"


def test_hidden_names_are_nowhere(api, monkeypatch):
    opened = []
    monkeypatch.setattr(app.os, "startfile", lambda target: opened.append(str(target)))
    assert api.hide_names(True)["hidden"]
    answer = api.send_email()
    assert re.fullmatch(r"CruzDiag_\d{4}-\d\d-\d\d\.html", answer["name"])
    everything = saved_text(api, answer) + opened[0] + str(api.result()) + answer["name"]
    assert ANA.pc not in everything and not re.search(r"\bAna\b", everything)
    assert ANA.model in everything and "[hidden]" in everything


def test_changing_the_choice_saves_another_file(api):
    first = api.save_report()
    api.hide_names(False)  # Nothing changed.
    assert api.save_report() == first
    api.hide_names(True)
    hidden = api.save_report()
    assert hidden["name"] != first["name"] and len(list(api._folder.iterdir())) == 2
    api.hide_names(False)
    assert ANA.pc in api.save_report()["name"]


def test_the_email_subject_says_which_pc_it_is(api, monkeypatch):
    opened = []
    monkeypatch.setattr(app.os, "startfile", lambda target: opened.append(str(target)))
    api.send_email()
    query = parse_qs(urlparse(opened[0]).query)
    assert query["subject"] == ["CruzDiag report: LAPTOP-ANA, Ana"]


def test_nothing_is_read_before_the_notice_is_accepted(tmp_path, monkeypatch):
    monkeypatch.setattr(identity, "read", lambda: pytest.fail("Read without consent"))
    api = app.Api(tmp_path / "settings.json", tmp_path)
    for call in (lambda: api.hide_names(True), lambda: api.start_scan("no_internet", "quick")):
        with pytest.raises(PermissionError):
            call()


def test_who_accepted_the_old_notice_sees_the_new_one(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"language": "es", "accepted": true}')
    api = app.Api(path, tmp_path)
    assert not api.boot()["accepted"] and api.boot()["language"] == "es"
    assert not api.boot()["restored"]
    api.accept()
    assert app.Api(path, tmp_path).boot()["accepted"]


@pytest.mark.parametrize(
    ("pc", "user", "part"),
    [
        ("PC-SALA", "José Núñez", "PC-SALA_José-Núñez"),
        ("PC", 'a/b\\c:d*e?"<f>|g', "PC_a-b-c-d-e-f-g"),
        ("PC_1", "..", "PC-1"),
        ("", "", ""),
        ("P" * 99, "用户", "P" * 40 + "_用户"),
        ("PC", "x\n\ty", "PC_x-y"),
    ],
)
def test_strange_names_give_a_valid_file(tmp_path, pc, user, part):
    who = Identity(pc, user)
    assert who.file_part() == part
    result = scan.ScanResult("slow_pc", 0)
    result.finished_at = datetime(2026, 1, 2)
    first = report.save("x", result, tmp_path, who)
    assert first.name == "_".join(filter(None, ("CruzDiag", part, "2026-01-02"))) + ".html"
    second = report.save("y", result, tmp_path, who)  # The same day.
    assert second.name == first.name.replace(".html", "-2.html") and first.read_text() == "x"


def test_a_name_cannot_put_code_in_the_report():
    who = Identity("<script>x</script>", "A & B")
    html = report.render(scan.ScanResult("slow_pc", 0), i18n.load("en"), "en", who)
    assert "<script" not in html and "A &amp; B" in html


def test_the_names_never_reach_the_log_or_a_crash_report(api, caplog, monkeypatch):
    monkeypatch.setattr(crash.socket, "gethostname", lambda: ANA.pc)
    monkeypatch.setenv("USERNAME", ANA.user)
    api._folder.write_text("a file, not a folder")
    assert not api.save_report()["ok"]
    assert "report.html not written" in caplog.text
    problem = api._crashes.record(ValueError(f"{ANA.pc} of {ANA.user}"), "window")
    assert ANA.pc not in caplog.text + str(problem) and "Ana" not in problem.message


BIOS = {"SystemManufacturer": "Dell Inc.", "SystemProductName": "XPS 13", "SystemFamily": "XPS"}
BOARD = {"BaseBoardManufacturer": "Boards", "BaseBoardProduct": "B-1"}


@pytest.mark.parametrize(
    ("found", "model", "board"),
    [
        (BIOS | BOARD, "Dell Inc. XPS 13", False),
        (BOARD | {"SystemProductName": "System Product Name"}, "Boards B-1", True),
        ({"SystemProductName": 5}, "", False),
        ({}, "", False),
    ],
)
def test_make_and_model(monkeypatch, found, model, board):
    monkeypatch.setattr(identity.windows, "values", lambda root, path: found)
    who = identity.read()
    assert (who.model, who.board) == (model, board)
    texts = i18n.load("en")
    expected = f"Motherboard: {model}" if board else model or texts["identity.unknown"]
    assert who.lines(texts)[2][1] == expected


def test_what_windows_does_not_give_never_stops_a_scan(monkeypatch):
    def denied(*args):
        raise Skipped("windows_no_answer")

    def broken(*args):
        raise OSError

    monkeypatch.setattr(identity.windows, "values", denied)
    monkeypatch.setattr(identity.socket, "gethostname", broken)
    monkeypatch.setattr(identity.ctypes, "WinDLL", broken)
    monkeypatch.setenv("COMPUTERNAME", "OTHER-PC")
    monkeypatch.delenv("USERNAME", raising=False)
    who = identity.read()
    assert who == Identity("OTHER-PC")
    assert who.lines(i18n.load("en"))[1][1] == "Not found"


def test_this_pc_has_a_name_and_a_user():
    who = identity.read()
    assert who.pc and who.user


@pytest.mark.parametrize("hide", (False, True))
def test_the_terminal_shows_them_and_can_hide_them(tmp_path, monkeypatch, hide):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings("en", reports_folder=str(tmp_path / "reports")), path)
    monkeypatch.setattr(identity, "read", lambda: ANA)
    monkeypatch.setitem(scan.PLANS, "low_disk", STEPS)
    options = ["scan", "low-disk", "--save", *(["--hide-names"] if hide else [])]
    answer = CliRunner().invoke(cli.build(path), options, env={"COLUMNS": "200"})
    (saved,) = (tmp_path / "reports").iterdir()
    assert answer.exit_code == 0 and ANA.model in answer.output
    for text in (answer.output, saved.read_text("utf-8")):
        assert (ANA.pc not in text) is hide
    assert (ANA.pc not in saved.name) is hide
