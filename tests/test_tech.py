"""Technician window: what its Python side answers."""

import json
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from cruzdiag import app, cli, compare, device, i18n, last_report, scan, settings, tech
from cruzdiag.model import Check, Step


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
    assert public == {
        "set_theme",
        "set_level",
        "set_mode",
        "restart_as_admin",
        "home",
        "open_last",
        "this_pc",
        "start_checks",
        "explain",
        "device_sheet",
        "device_reading",
        "start_advanced",
        "advanced_facts",
        "personal_data",
        "preview",
        "options",
        "choose_folder",
        "reset_folder",
        "set_limit",
        "set_servers",
        "set_sites",
        "reset_tests",
        "open_report",
        "compare_with",
        "save_document",
        "document_text",
        "ticket",
        "export_settings",
        "import_settings",
        "look_for_updates",
        "open_releases",
        "set_solutions",
        "solutions",
        "prepare_solution",
        "prepare_cleaning",
        "prepare_undo",
        "apply_solution",
        "solution_step",
        "history",
        "keep_unfinished",
    }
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
    assert len(rows["no_internet"]["steps"]) == 7
    assert all(row["steps"] for row in rows.values())
    full = [step.name for step in tech.FULL]
    real = {s.name for name in scan.PLANS for s in scan.PLANS[name]}
    assert full == rows["full"]["steps"] and len(full) == len(set(full)) and set(full) == real


def test_a_broken_network_does_not_stop_the_other_checks_of_the_full_diagnosis():
    layers = [step.layer for step in tech.FULL]
    assert layers == sorted(layers) and any(layers)


def names(*args):
    return [step.name for step in tech.plan(*args)]


def test_choosing_a_network_check_also_brings_the_ones_before_it():
    assert names("manual", ["dns", "memory"]) == [
        "memory",
        "adapter",
        "local_ip",
        "router",
        "internet_ip",
        "dns",
    ]
    assert names("manual", ["processor", "windows_disk"]) == ["windows_disk", "processor"]


def test_each_check_can_be_chosen_alone(api):
    for module in api.home()["modules"]:
        chosen = names("manual", [module["name"]], module["level"], module["mode"])
        assert chosen[-1] == module["name"] and (len(chosen) == 1 or module["layer"])
        assert module["cost"] in ("fast", "medium", "slow")


def test_a_symptom_runs_the_same_checks_as_the_terminal():
    for symptom in scan.PLANS:
        assert tech.plan(symptom) == scan.PLANS[symptom]


@pytest.mark.parametrize("choice", (("manual", []), ("manual", ["x"]), ("x", [])))
def test_nothing_starts_without_real_checks(api, choice):
    with pytest.raises((ValueError, KeyError)):
        api.start_checks(*choice)
    assert api._session is None


def test_a_scan_needs_consent(api):
    api._settings.accepted = False
    with pytest.raises(PermissionError):
        api.start_checks("full", [])


def test_the_window_sees_each_result_with_its_time(api, monkeypatch):
    def after(checks):
        checks[0] = Check("router", "ping_ignored", "ok")

    def limit(context):
        return Check("internet_ip", "replies", "ok", {"n": context.limits.memory[0], "total": 99})

    router = Check("router", "replies", "warning", {"n": 0, "total": 4})
    steps = (
        Step("router", lambda context: router, 1, 5, True),
        Step("internet_ip", limit, 1, 5, True, after),
    )
    monkeypatch.setattr(tech, "FULL", steps)
    api._settings.limits = {"memory": [70, 80]}
    api.start_checks("full", [])
    api._session.wait()
    state = api.progress()
    assert state["steps"] == ["router", "internet_ip"] and not state["running"]
    assert [check["data"] for check in state["checks"]] == ["ping_ignored", "replies"]
    assert state["checks"][1]["values"]["n"] == 70  # The limits of the technician.
    events = [(event["data"], event["corrected"]) for event in state["events"]]
    assert events == [("replies", False), ("replies", False), ("ping_ignored", True)]
    assert all(len(event["time"]) == 8 for event in state["events"])


class Usage:
    def top(self):
        return [("browser.exe", 2.5)], [("game.exe", 40.0)]


def explained(api, monkeypatch, *checks, symptom="full", missing=0):
    """What the window shows after a finished scan with these results."""
    monkeypatch.setattr(tech.startup, "programs", lambda facts: ["Chat"])
    api._session = scan.ScanSession(symptom, ())
    api._session.wait()
    api._session.result.checks, api._session.result.total = list(checks), len(checks) + missing
    return api.explain()


DISK = Check("windows_disk", "drive_free", "critical")
SLOW = Check("memory", "memory_use", "warning")
NO_DNS = Check("dns", "names_found", "critical", {"n": 0, "total": 2})
NO_WEB = Check("web", "earlier_failed", "not_tested")
WEB = Check("web", "pages_opened", "ok", {"n": 2, "total": 2})


def test_full_diagnosis_gives_one_cause_per_problem(api, monkeypatch):
    api._settings.dns_servers, api._settings.test_sites = ["192.0.2.1"], ["https://a.test"]
    monkeypatch.setattr(compare, "ask_servers", lambda servers: dict.fromkeys(servers, True))
    monkeypatch.setattr(compare, "open_sites", None)  # DNS fails, so no site is opened.
    found = explained(api, monkeypatch, SLOW, DISK, NO_DNS, NO_WEB)
    assert [(c["key"], c["layer"]) for c in found["causes"]] == [
        ("windows_disk", False),
        ("dns_this_pc", True),
        ("memory", False),
    ]
    assert found["servers"] == [("192.0.2.1", True)] and found["sites"] == []
    assert not found["clean"]


def test_a_skipped_check_of_the_pc_does_not_make_the_network_unsure(api, monkeypatch):
    skipped = Check("memory", "too_long", "skipped")
    monkeypatch.setattr(compare, "ask_servers", lambda servers: {})
    (root,) = explained(api, monkeypatch, skipped, NO_DNS)["causes"]
    assert root["key"] == "dns_critical" and not root["unsure"]


def test_a_closed_site_is_one_more_problem_but_never_with_a_network_failure(api, monkeypatch):
    api._settings.test_sites = ["https://a.test"]
    monkeypatch.setattr(compare, "open_sites", lambda sites: dict.fromkeys(sites, "no_name"))
    found = explained(api, monkeypatch, DISK, WEB)
    assert [c["key"] for c in found["causes"]] == ["windows_disk", "own_site"]
    assert found["closed"] == 1 and not found["clean"]
    slow = Check("dns", "names_found", "warning", {"n": 1, "total": 2})
    assert [c["key"] for c in explained(api, monkeypatch, slow, WEB)["causes"]] == ["dns_warning"]


def test_programs_are_only_shown_for_what_was_measured(api, monkeypatch):
    api._usage = Usage()
    starts = Check("startup", "startup_apps", "ok", {"n": 1})
    found = explained(api, monkeypatch, SLOW, starts)
    assert found["programs"] == {"memory": [("browser.exe", 2.5)]} and found["startup"] == ["Chat"]
    found = explained(api, monkeypatch, SLOW, starts, missing=1)
    assert found["programs"] == {} and found["startup"] is None  # The scan was stopped.
    api._usage = None
    assert explained(api, monkeypatch, WEB)["programs"] == {}


def test_a_silent_router_alone_is_not_blamed(api, monkeypatch):
    silent = Check("router", "replies", "warning", {"n": 0, "total": 4})
    found = explained(api, monkeypatch, silent, symptom="manual")
    assert found["unsettled"] and not found["causes"] and not found["clean"]


def test_mechanical_disk_is_said_when_the_pc_may_be_slow(api, monkeypatch):
    hdd = Check("disk_type", "mechanical_disk", "ok")
    assert explained(api, monkeypatch, hdd)["mechanical"]
    assert not explained(api, monkeypatch, hdd, symptom="low_disk")["mechanical"]


def test_every_scan_of_the_window_has_its_advice():
    texts = i18n.load("en", technician=True)
    for symptom in ("full", "manual", *(scan.PLANS.keys() - {"not_sure"})):
        assert f"root.none_{symptom}" in texts


def test_own_sites_add_their_time(api):
    def seconds():
        home = api.home()
        web = next(m["seconds"] for m in home["modules"] if m["name"] == "web")
        return [*(row["seconds"] for row in home["symptoms"]), web]

    before = seconds()
    api._settings.test_sites = ["https://a.test"]
    assert [new - old for new, old in zip(seconds(), before, strict=True)] == [1, 0, 0, 0, 0, 1, 1]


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


def test_this_pc_needs_consent_and_never_reads_private_data(api, monkeypatch):
    def broken(*args):
        raise AssertionError("It must not be read")

    monkeypatch.setattr(device, "_ask_personal", broken)
    row = {"Caption": "Microsoft Windows 11 Pro", "BuildNumber": "1", "OSArchitecture": "64-bit"}
    monkeypatch.setattr(device, "_ask", lambda context, part: [row])
    facts = api.this_pc()
    assert [fact["name"] for fact in facts] == list(tech.PC_SUMMARY)
    api._settings.accepted = False
    with pytest.raises(PermissionError):
        api.this_pc()


def test_the_sheet_never_reads_the_private_data_until_it_is_asked(api, monkeypatch):
    def broken(*args):
        raise AssertionError("It must not be read")

    named = device.Fact("device.system", "device.is", {"name": "Windows"})
    seen = []

    def part(context):
        seen.append(api.device_reading())
        return [named]

    monkeypatch.setattr(device, "PARTS", (("device.system", part),))
    monkeypatch.setattr(device, "PERSONAL_PARTS", (("device.mac", broken),))
    sheet = api.device_sheet()
    assert [fact["name"] for fact in sheet["facts"]] == seen == ["device.system"]
    mac = device.Fact("device.mac", "device.is", {"name": "invented"})
    monkeypatch.setattr(device, "PERSONAL_PARTS", (("device.mac", lambda context: [mac]),))
    assert [fact["values"] for fact in api.personal_data()] == [{"name": "invented"}]
    api._settings.accepted = False
    for method in (api.device_sheet, api.personal_data):
        with pytest.raises(PermissionError):
            method()


def scanned(api, symptom="full"):
    api._session = scan.ScanSession(symptom, ())
    api._session.wait()
    api._session.result.checks, api._session.result.total = [DISK_C], 1


DISK_C = Check("windows_disk", "drive_free", "critical", dict(drive="C", free=4, size=9, n=1))


@pytest.mark.parametrize("language, full", (("en", "General diagnosis"), ("es", "Diagnóstico")))
def test_the_report_says_which_scan_it_was(api, language, full):
    api.set_language(language)
    for symptom in ("full", "manual", "no_internet", "slow_pc", "low_disk"):
        scanned(api, symptom)
        html = api.preview()
        assert "<h1></h1>" not in html and "4 GB" in html
        assert (f"<h1>{full}" in html) == (symptom == "full")


def test_what_is_saved_is_the_preview_and_home_remembers_it(api):
    scanned(api)
    saved = api.save_report()
    assert saved["ok"] and api.save_report() == saved
    (file,) = api._folder.iterdir()
    assert file.read_text("utf-8") == api.preview()
    last = api.home()["last"]
    assert last["symptom"] == "full" and last["counts"]["critical"] == 1


def test_after_changing_the_language_or_the_folder_the_report_is_saved_again(
    api, tmp_path, monkeypatch
):
    scanned(api)
    first = api.save_report()
    api.set_language("es")
    assert api.save_report()["name"] != first["name"]
    monkeypatch.setattr(tech, "ask_folder", lambda start: str(tmp_path / "other"))
    assert api.choose_folder()["ok"]
    assert api.save_report()["folder"] == str(tmp_path / "other")
    assert settings.load(api._path)[0].reports_folder == str(tmp_path / "other")
    monkeypatch.setattr(settings, "default_reports_folder", lambda: tmp_path / "default")
    assert api.reset_folder()["ok"] and api.options()["folder"] == str(tmp_path / "default")
    assert api.options()["default_folder"] and not settings.load(api._path)[0].reports_folder


def test_a_folder_that_does_not_work_or_no_answer_changes_nothing(api, tmp_path, monkeypatch):
    before, blocked = api.options(), tmp_path / "file"
    blocked.touch()
    monkeypatch.setattr(tech, "ask_folder", lambda start: str(blocked))
    assert api.choose_folder()["folder_error"]
    monkeypatch.setattr(tech, "ask_folder", lambda start: None)
    assert api.choose_folder() == {"ok": True, "changed": False}
    assert api.options() == before


def test_reset_removes_tests_added_by_the_terminal_after_the_window_opened(api):
    answer = CliRunner().invoke(
        cli.build(api._path),
        ["settings", "--add-site", "a.test", "--dns-server", "9.9.9.9", "--limit", "memory=70,80"],
    )
    assert answer.exit_code == 0
    assert api.reset_tests()["ok"]
    assert settings.load(api._path)[0] == settings.Settings(accepted=True, notice=settings.NOTICE)
    # A later unrelated save must not repeat the reset.
    answer = CliRunner().invoke(cli.build(api._path), ["settings", "--add-site", "b.test"])
    assert answer.exit_code == 0
    assert api.set_theme("light")["ok"]
    assert settings.load(api._path)[0].test_sites == ["https://b.test"]


def test_settings_saves_what_is_right_as_it_was_understood(api):
    assert api.set_limit("memory", ["70", " 80 "])["clean"] == ["70", "80"]
    assert api.set_servers(["9.9.9.9", "", " 9.9.9.9"])["clean"] == ["9.9.9.9", "", "9.9.9.9"]
    assert api.set_sites(["", "A.test", "", "", ""])["clean"][1] == "https://a.test"
    saved, restored = settings.load(api._path)
    assert not restored and saved.limits == {"memory": [70, 80]}
    assert saved.dns_servers == ["9.9.9.9"] and saved.test_sites == ["https://a.test"]
    assert api.set_sites([""] * 5)["ok"] and api.options()["sites"] == []
    assert api.reset_tests()["ok"]
    assert settings.load(api._path)[0] == settings.Settings(accepted=True, notice=settings.NOTICE)


@pytest.mark.parametrize(
    "method, arguments, wrong",
    (
        ("set_limit", ("memory", ["90", "80"]), 0),
        ("set_limit", ("memory", ["", "80"]), 0),
        ("set_limit", ("processor", ["80.5", "101"]), 0),
        ("set_limit", ("disk_gb", ["10", "50"]), 0),
        ("set_servers", (["9.9.9.9", "dns.example.com", ""],), 1),
        ("set_servers", (["", " ", ""],), 0),
        ("set_sites", (["a.test", "", "https://user:secret@a.test", "", ""],), 2),
    ),
)
def test_settings_says_which_field_is_wrong_and_saves_nothing(api, method, arguments, wrong):
    before = api._path.read_text("utf-8")
    assert getattr(api, method)(*arguments) == {"ok": False, "wrong": wrong}
    assert api._path.read_text("utf-8") == before
    assert settings.load(api._path) == (api._settings, False)


def test_the_command_alone_opens_the_window(tmp_path, monkeypatch):
    path, opened = tmp_path / "settings.json", []
    settings.save(settings.Settings("es", "light", True, str(tmp_path / "Informes")), path)
    monkeypatch.setattr(app, "has_webview2", lambda: True)
    monkeypatch.setattr(app, "create_window", lambda api: opened.append(api) or MagicMock())
    monkeypatch.setattr(app.webview, "start", lambda: None)
    assert CliRunner().invoke(cli.build(path), []).exit_code == 0
    (api,) = opened
    assert isinstance(api, tech.TechApi) and api._folder == tmp_path / "Informes"
    assert (api._language, api._theme) == ("es", "light")


def test_every_check_and_place_has_its_tab():
    """In one tab only, so none is missing from the window and no list is long."""
    steps = {s.name for s in (*tech.ADVANCED, *tech.HISTORY, *tech.FULL, *tech.DEEP)}
    for tabs, names in ((tech.CATEGORIES, steps), (tech.PLACE_TABS, set(tech.places.PLACES))):
        listed = [name for group in tabs.values() for name in group]
        assert sorted(listed) == sorted(names)
        assert max(map(len, tabs.values())) <= 8


def test_the_words_of_the_search_are_of_something_that_exists():
    texts = i18n.load("en", technician=True)
    script = (Path(tech.__file__).parent / "ui" / "tech.js").read_text("utf-8")
    known = {name for group in tech.CATEGORIES.values() for name in group}
    known |= {*tech.SYMPTOMS, "full", *tech.places.PLACES, *tech.fixes.FIXES}
    known |= set(re.findall(r'\["(\w+)", "\w+", "\w+\.\w+"\]', script))
    words = {key.removeprefix("words.") for key in texts if key.startswith("words.")}
    assert words <= known
