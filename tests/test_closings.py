"""Programs that failed. Every program is invented, except in the last test, which reads this PC."""

import json
import re

import pytest
from typer.testing import CliRunner

from cruzdiag import cause, cli, closings, i18n, report, scan, settings, tech
from cruzdiag.identity import Identity
from cruzdiag.model import Context, Skipped


def answer(*programs, days=100.5):
    keys = ("Name", "Count", "First")
    found = [dict(zip(keys, (*program, 1)[:3], strict=True)) for program in programs]
    return {"days": days, "programs": found}


@pytest.fixture
def windows_says(monkeypatch):
    def say(raw):
        monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))

    return say


@pytest.mark.parametrize(
    ("raw", "data", "status", "values"),
    [
        (answer(), "closings_none", "ok", {"days": 7}),
        (answer(("a.exe", 2), ("b.exe", 2)), "closings_found", "ok", dict(n=4, most=2, days=7)),
        (
            answer(("a.exe", 1), ("b.exe", 3)),
            "closings_found",
            "warning",
            dict(n=4, most=3, days=7),
        ),
        # The log of Windows may be newer than 7 days: it does not say more than it knows.
        (answer(days=2.9), "closings_none", "ok", {"days": 2}),
        (answer(days=0.1), "closings_none", "ok", {"days": 1}),
    ],
)
def test_only_the_same_program_failing_again_is_a_warning(windows_says, raw, data, status, values):
    windows_says(raw)
    found = closings.check_closings(Context())
    assert (found.data, found.status, found.values) == (data, status, values)
    for language in i18n.LANGUAGES:
        text = i18n.load(language)[f"data.{data}"].format(**values)
        assert re.findall(r"\d+", text) == [str(n) for n in values.values()]


def test_an_answer_that_cannot_be_read_is_skipped(windows_says):
    for raw in ({}, {"days": None, "programs": []}, {"days": 9, "programs": [{}]}):
        windows_says(raw)
        context = Context()
        with pytest.raises(Skipped, match="windows_no_answer"):
            closings.check_closings(context)
        assert closings.programs(context.facts) == []


def test_the_query_only_reads():
    words = set(re.findall(r"\b[A-Za-z]+-[A-Z]\w+", closings.QUERY))
    assert words == {
        "Get-WinEvent",
        "Get-Date",
        "Group-Object",
        "ConvertTo-Json",
        "ForEach-Object",
    }


NAMES = answer(*((f"secret-{n}.exe", n) for n in range(1, 8)))


def test_the_names_never_reach_the_client_window_or_the_report(windows_says):
    windows_says(NAMES)
    session = scan.ScanSession("apps_closing", (closings.STEP,))
    session.wait()
    assert closings.programs(session.facts)[0] == ("secret-7.exe", 7)
    assert len(closings.programs(session.facts)) == closings.TOP
    shown = json.dumps(session.result.to_dict()) + json.dumps(session.progress())
    for language in i18n.LANGUAGES:
        shown += report.render(session.result, i18n.load(language), language, Identity())
    assert "28" in shown and "secret" not in shown


def test_the_symptom_looks_at_failures_memory_and_disk():
    steps = [step.name for step in scan.PLANS["apps_closing"]]
    assert steps == ["closings", "windows_disk", "memory", "windows_settings"]


def test_the_technician_window_gets_the_names_and_the_cause(windows_says, tmp_path):
    windows_says(NAMES)
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    api.start_checks("manual", ["closings"])
    api._session.wait()
    found = api.explain()
    assert found["closings"][0] == ("secret-7.exe", 7)
    assert [root["key"] for root in found["causes"]] == ["closings"]
    assert found["causes"][0]["command"] == cause.COMMANDS["closings"] == "perfmon /rel"
    # The report says which apps failed, because the technician needs it.
    assert "secret-7.exe" in api.preview() and "secret" not in json.dumps(api.progress())


def test_the_terminal_shows_the_names_and_saves_them(windows_says, tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(reports_folder=str(tmp_path / "reports")), path)
    monkeypatch.setitem(scan.PLANS, "apps_closing", (closings.STEP,))
    texts = i18n.load("en", technician=True)

    def shown(raw):
        windows_says(raw)
        done = CliRunner().invoke(cli.build(path), ["scan", "apps-closing", "--save"])
        assert done.exit_code == 0, done.output
        return done.output

    output = shown(NAMES)
    assert "7   secret-7.exe" in output and texts["closings.title"] in output
    output = shown(answer())
    assert texts["root.none_apps_closing"] in output and texts["tech.closings"] not in output
    saved = [file.read_text("utf-8") for file in (tmp_path / "reports").iterdir()]
    assert sorted("secret-7.exe" in html for html in saved) == [False, True]


@pytest.mark.parametrize("period", (closings.QUERY, closings.QUERY.replace("<= 604800000", "< 0")))
def test_this_pc_answers(monkeypatch, period):
    """The second time asks for a period without events, which Windows gives as an error."""
    monkeypatch.setattr(closings, "QUERY", period)
    found = closings.check_closings(Context())
    assert found.data in ("closings_none", "closings_found") and found.values["days"] >= 1
    if period.count("< 0"):
        assert found.data == "closings_none"
