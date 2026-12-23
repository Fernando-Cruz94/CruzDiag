"""The advanced part of the device sheet, and the longest wait of each part.

Everything is invented, except in the last test, which reads this PC.
"""

import threading
import time

import pytest
from typer.testing import CliRunner

from cruzdiag import cli, device, i18n, scan, settings, tech
from cruzdiag.model import Check, Skipped, Step

VERSION = "F.42-invented"


def step(name, data, status="ok", **values):
    return Step(name, lambda context: Check(name, data, status, values), 0.1, 5)


def bios(context):
    context.facts["bios"] = {"version": [("Maker", VERSION)]}
    return Check("bios", "bios_no_date", "ok")


def broken(context):
    raise ValueError("bug")


def refused(context):
    raise Skipped("needs_admin")


@pytest.fixture
def invented(monkeypatch):
    groups = (
        (
            "device.security",
            (
                Step("disk_health", refused, 0.1, 5),
                step("firewall", "firewall_off", "warning", off=1, total=3),
                Step("bios", bios, 0.1, 5),
            ),
        ),
        ("device.windows", (Step("events", broken, 0.1, 5), step("startup", "startup_apps", n=7))),
    )
    fact = device.Fact("device.system", "device.is", {"name": "Windows"})
    monkeypatch.setattr(device, "ADVANCED", groups)
    monkeypatch.setattr(device, "PARTS", (("device.system", lambda context: [fact]),))


@pytest.fixture
def api(tmp_path):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    return api


def test_a_part_that_never_answers_does_not_stop_the_sheet(monkeypatch):
    free = threading.Event()
    fine = device.Fact("device.screen", "device.not_present")
    parts = (
        ("device.system", lambda context: free.wait(20)),
        ("device.screen", lambda context: [fine]),
    )
    monkeypatch.setattr(device, "LIMIT", 0.1)
    start = time.monotonic()
    sheet = device.read(parts=parts)
    free.set()
    assert time.monotonic() - start < 5
    late = device.Fact("device.system", "data.too_long", status="skipped")
    assert sheet.facts[:2] == [late, fine] and sheet.problems == []


def test_the_parts_share_what_windows_answered():
    asked = []

    def part(context):
        if "windows" not in context.facts:
            asked.append(1)
            context.facts["windows"] = Skipped("windows_no_answer")
        raise Skipped("windows_no_answer")

    device.read(parts=(("device.system", part), ("device.computer", part)))
    assert asked == [1]


def test_the_advanced_part_has_the_checks_of_a_scan(monkeypatch):
    steps = [step for _, group in device.ADVANCED for step in group]
    every = tech.plan("full", level="advanced")
    assert all(step in every for step in steps) and len(set(steps)) == len(steps) == 10
    # The essential services are not in the sheet: they are only for a scan.
    assert {s.name for s in tech.ADVANCED} - {s.name for s in steps} == {"services"}
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        assert all(title in texts for title, _ in device.ADVANCED)
        assert all(f"check.{step.name}" in texts for step in steps)


def test_one_that_fails_does_not_hide_the_others(invented, api):
    state = api.start_advanced()
    api._advanced.wait()
    state = api.advanced_facts()
    assert state["complete"] and not state["running"]
    found = {
        g["title"]: [(f["name"], f["data"], f["status"]) for f in g["facts"]]
        for g in state["groups"]
    }
    assert found == {
        "device.security": [
            ("check.disk_health", "data.needs_admin", "skipped"),
            ("check.firewall", "data.firewall_off", "warning"),
            ("check.bios", "data.bios_no_date", "ok"),
            ("tech.bios", "device.is", ""),
        ],
        "device.windows": [
            ("check.events", "data.check_failed", "skipped"),
            ("check.startup", "data.startup_apps", "ok"),
        ],
    }
    assert state["groups"][0]["facts"][-1]["values"] == {"name": f"Maker {VERSION}"}
    assert len(list(api._crashes.folder.iterdir())) == 1


def test_it_needs_consent_and_does_not_touch_the_last_scan(invented, api, monkeypatch):
    with pytest.raises(RuntimeError):
        api.advanced_facts()
    scanned = api._session = scan.ScanSession("full", ())
    api.start_advanced()
    assert api._session is scanned
    api._settings.accepted = False
    with pytest.raises(PermissionError):
        api.start_advanced()


def test_a_scan_stops_the_advanced_part(api, monkeypatch):
    free = threading.Event()

    def slow(context):
        free.wait(20)
        return Check("updates", "windows_no_answer", "skipped")

    monkeypatch.setattr(device, "ADVANCED", (("device.windows", (Step("updates", slow, 1, 30),)),))
    monkeypatch.setitem(scan.PLANS, "low_disk", (step("temporary", "temporary_gb", n=1),))
    assert api.start_advanced()["running"]
    api.start_checks("low_disk", [])
    state = api.advanced_facts()
    free.set()
    # It is not complete, so the window reads it again when the technician comes back.
    assert not state["running"] and not state["complete"]


def terminal(tmp_path, *options, saved="basic", language="en"):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(language, level=saved), path)
    done = CliRunner().invoke(cli.build(path), ["device", *options])
    assert done.exit_code == 0, done.output
    return done.output


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_terminal_follows_the_level(invented, tmp_path, monkeypatch, language):
    monkeypatch.setenv("COLUMNS", "200")
    texts = i18n.load(language, technician=True)
    for options, saved, advanced in (
        ([], "basic", False),
        ([], "advanced", True),
        (["--level", "advanced"], "basic", True),
        (["--level", "basic"], "advanced", False),
    ):
        output = terminal(tmp_path, *options, saved=saved, language=language)
        assert "Windows" in output
        for text in (VERSION, texts["check.firewall"], texts["data.needs_admin"]):
            assert (text in output) == advanced
        assert (texts["device.security"] in output) == advanced


def test_this_pc_answers():
    session = device.start_advanced()
    session.wait(200)
    assert session.result.complete and not session.result.problems
    texts = i18n.load("en", technician=True)
    for title, facts in device.advanced(session):
        assert texts[title]
        for fact in facts:
            assert texts[fact.name] and texts[fact.data].format(**fact.values)
