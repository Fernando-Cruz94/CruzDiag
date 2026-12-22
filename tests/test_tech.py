"""Technician window: what its Python side answers."""

import json

import pytest
from typer.testing import CliRunner

from cruzdiag import app, cli, device, last_report, scan, settings, tech
from cruzdiag.model import Check


@pytest.fixture
def api(tmp_path, monkeypatch):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    return api


def report(folder, *statuses, total=None):
    saved = folder / "report.html"
    saved.write_text("invented", "utf-8")
    result = scan.ScanResult("low_disk", total or len(statuses))
    result.checks = [Check("windows_disk", "drive_free", status) for status in statuses]
    last_report.remember(result, saved, folder)
    return saved


def test_only_the_technician_has_these_methods():
    public = {name for name in vars(tech.TechApi) if not name.startswith("_")}
    assert public == {"set_theme", "home", "open_last", "this_pc"}
    assert not any(hasattr(app.Api, name) for name in public)


def test_only_the_technician_gets_the_technician_texts(api, tmp_path):
    client = app.Api(tmp_path / "other.json", tmp_path).boot()["texts"]["en"]
    assert "home.title" in api.boot()["texts"]["en"] and "home.title" not in client


def test_theme_is_remembered_and_a_wrong_one_is_not_saved(api):
    assert api.set_theme("light")["ok"] and not api.set_theme("blue")["ok"]
    assert settings.load(api._path)[0].theme == "light"


def test_home_counts_the_real_checks(api):
    rows = {row["name"]: row for row in api.home()["symptoms"]}
    assert list(rows) == [*tech.SYMPTOMS, "full"]
    assert rows["no_internet"]["checks"] == 6
    assert rows["apps_closing"]["checks"] == rows["no_audio"]["checks"] == 0
    names = [step.name for step in tech.FULL]
    real = {s.name for name in ("no_internet", "slow_pc", "low_disk") for s in scan.PLANS[name]}
    assert len(names) == len(set(names)) == rows["full"]["checks"] and set(names) == real


def test_a_broken_network_does_not_stop_the_other_checks_of_the_full_diagnosis():
    layers = [step.layer for step in tech.FULL]
    assert layers == sorted(layers) and any(layers)


def test_home_without_reports(api):
    assert api.home()["last"] is None and not api.open_last()["ok"]


def test_home_shows_the_last_report_but_not_its_path(api, monkeypatch):
    opened = []
    monkeypatch.setattr(tech.os, "startfile", opened.append)
    saved = report(api._path.parent, "ok", "critical", "skipped", total=5)
    last = api.home()["last"]
    assert last["counts"] == {"critical": 1, "warning": 0, "skipped": 1}
    assert not last["complete"] and "path" not in last
    assert api.open_last()["ok"] and opened == [str(saved)]
    saved.unlink()
    assert api.home()["last"] is None and not api.open_last()["ok"]


@pytest.mark.parametrize("damage", ("{", "[]", "{}", '{"path": 3}'))
def test_a_damaged_record_is_the_same_as_none(tmp_path, damage):
    (tmp_path / "last_report.json").write_text(damage)
    assert last_report.read(tmp_path) is None


def test_the_record_only_opens_reports(tmp_path):
    report(tmp_path, "ok")
    file, program = tmp_path / "last_report.json", tmp_path / "program.exe"
    program.touch()
    file.write_text(json.dumps(json.loads(file.read_text()) | {"path": str(program)}))
    assert last_report.read(tmp_path) is None


def test_this_pc_needs_consent_and_never_reads_personal_data(api, monkeypatch):
    def broken(*args):
        raise AssertionError("It must not be read")

    monkeypatch.setattr(device, "_ask_personal", broken)
    monkeypatch.setattr(device.socket, "gethostname", broken)
    row = {"Caption": "Microsoft Windows 11 Pro", "BuildNumber": "1", "OSArchitecture": "64-bit"}
    monkeypatch.setattr(device, "_ask", lambda context, part: [row])
    facts = api.this_pc()
    assert [fact["name"] for fact in facts] == list(tech.PC_SUMMARY)
    api._settings.accepted = False
    with pytest.raises(PermissionError):
        api.this_pc()


def test_the_command_alone_opens_the_window(tmp_path, monkeypatch):
    path, opened = tmp_path / "settings.json", []
    settings.save(settings.Settings("es", "light", True, str(tmp_path / "Informes")), path)
    monkeypatch.setattr(app, "has_webview2", lambda: True)
    monkeypatch.setattr(app, "create_window", opened.append)
    monkeypatch.setattr(app.webview, "start", lambda: None)
    assert CliRunner().invoke(cli.build(path), []).exit_code == 0
    (api,) = opened
    assert isinstance(api, tech.TechApi) and api._folder == tmp_path / "Informes"
    assert (api._language, api._theme) == ("es", "light")
