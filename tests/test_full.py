"""Full mode: its new checks, the evidence, the conclusion and the permission of the client.

Every answer is invented, except in the last test, which reads this PC.
"""

import json
import os
import re
import sys
import time

import pytest
from typer.testing import CliRunner

from cruzdiag import (
    admin,
    app,
    cause,
    cli,
    condition,
    drivers,
    events,
    explain,
    full,
    i18n,
    kernel,
    report,
    scan,
    settings,
    tech,
    updates,
    windows,
)
from cruzdiag.identity import Identity
from cruzdiag.model import MODES, Check, Context, Skipped, Step

SECRET = "Secret-Name"


@pytest.fixture
def windows_says(monkeypatch):
    def say(raw):
        monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))

    return say


def shown(check):
    """The result, once its text has been filled in the two languages of the client."""
    for language in i18n.LANGUAGES:
        text = i18n.load(language)[f"data.{check.data}"].format(**check.values)
        assert "{" not in text
        numbers = {int(number) for number in re.findall(r"\d+", text)}
        assert numbers >= set(check.values.values())
    return check.data, check.status, check.values


def context():
    return Context(days=MODES["full"])


# Reports of Windows and dumps


def reported(*rows, days=100.5):
    keys = ("Type", "Code", "Count")
    return {"days": days, "reports": [dict(zip(keys, row, strict=True)) for row in rows]}


@pytest.mark.parametrize(
    ("raw", "status", "found"),
    [
        (reported(), "ok", {}),
        (reported(("APPCRASH", "", 9), ("MoAppHang", "", 2)), "ok", {}),
        (
            reported(("LiveKernelEvent", "141", 1), ("RADAR", "", 3)),
            "ok",
            dict(graphics=1, other=3),
        ),
        (reported(("LiveKernelEvent", "141", 1), ("LiveKernelEvent", "117", 1)), "warning", 2),
        (reported(("LiveKernelEvent", "1b8", 9)), "ok", {"other": 9}),
        (reported(("LiveKernelEvent", "0x00000124", 1)), "warning", {"hardware": 1}),
        (reported(("BlueScreen", "124", 1)), "critical", {"blue": 1}),
    ],
)
def test_reports_only_blame_a_part_when_their_code_says_it(windows_says, raw, status, found):
    windows_says(raw)
    check = kernel.check_reports(context())
    assert shown(check)[1] == status
    found = {"graphics": found} if isinstance(found, int) else found
    assert {k: v for k, v in check.values.items() if v and k != "days"} == found


def test_a_report_that_is_sent_again_is_not_a_new_failure():
    """Windows repeats old reports for months, so the query uses their number and real date."""
    assert "Sort-Object Type, Code, Number -Unique" in kernel.QUERY
    assert "Properties[15]" in kernel.QUERY and "-lt $start" in kernel.QUERY


def dump(folder, days, name="a.dmp"):
    path = folder / "Minidump" / name if name != "MEMORY.DMP" else folder / name
    path.parent.mkdir(exist_ok=True)
    path.touch()
    when = time.time() - days * kernel.DAY - 60
    os.utime(path, (when, when))


def test_dumps_count_by_their_date_and_are_never_opened(tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "SYSTEM", tmp_path / "System32")
    assert shown(kernel.check_dumps(context()))[:2] == ("dumps_none", "ok")
    dump(tmp_path, 90, "old.dmp")
    assert kernel.check_dumps(context()).data == "dumps_none"
    dump(tmp_path, 3)
    dump(tmp_path, 3, "MEMORY.DMP")  # The complete dump of the same failure.
    dump(tmp_path, 12, "b.dmp")
    monkeypatch.setattr("builtins.open", None)
    expected = ("dumps_found", "critical", {"n": 2, "last": 3, "days": 30})
    assert shown(kernel.check_dumps(context())) == expected


@pytest.mark.parametrize(("allowed", "reason"), ((False, "needs_admin"), (True, "windows_no")))
def test_a_folder_of_dumps_that_is_closed_is_skipped(tmp_path, monkeypatch, allowed, reason):
    def refuse(self):
        raise PermissionError(5, "no")

    monkeypatch.setattr(windows, "SYSTEM", tmp_path / "System32")
    (tmp_path / "Minidump").mkdir()
    monkeypatch.setattr(kernel.Path, "iterdir", refuse)
    monkeypatch.setattr(admin, "is_admin", lambda: allowed)
    with pytest.raises(Skipped, match=reason):
        kernel.check_dumps(context())


# Updates, drivers and graphics


def failed(*rows, days=60.0):
    keys = ("Name", "Count", "Fixed")
    return {"days": days, "failed": [dict(zip(keys, row, strict=True)) for row in rows]}


@pytest.mark.parametrize(
    ("raw", "data", "status"),
    [
        (failed(), "failures_none", "ok"),
        (failed((SECRET, 5, True)), "failures_none", "ok"),
        (failed((SECRET, 1, False), ("b", 1, False)), "failures_found", "ok"),
        (failed((SECRET, 2, False)), "failures_found", "warning"),
    ],
)
def test_only_an_update_that_keeps_failing_is_a_problem(windows_says, raw, data, status):
    windows_says(raw)
    found = context()
    assert shown(updates.check_failures(found))[:2] == (data, status)
    assert (SECRET in dict(updates.failures(found.facts))) == (data == "failures_found")


def driver(name, days, signed=True):
    return {"Name": name, "Days": days, "Signed": signed}


def test_an_old_driver_is_not_a_problem_and_one_without_signature_is(windows_says):
    rows = [driver("a", drivers.OLD - 1), driver("b", drivers.OLD), driver("b", drivers.OLD)]
    windows_says({"total": 200, "drivers": rows})
    values = {"total": 200, "unsigned": 0, "old": 1}
    assert shown(drivers.check_drivers(context())) == ("drivers_found", "ok", values)
    windows_says({"total": 200, "drivers": [*rows, driver(None, None, False)]})
    found = context()
    assert shown(drivers.check_drivers(found))[1] == "warning"
    assert drivers.names(found.facts) == [("", "unsigned"), ("b", "old")]


def card(code=0, inf="oem1.inf", days=100):
    return {"Name": SECRET, "Version": "1.2", "Inf": inf, "Days": days, "Code": code}


@pytest.mark.parametrize(
    ("cards", "data", "status"),
    [
        ([], "graphics_none", "ok"),
        ([card(), card(days=900)], "graphics_fine", "ok"),
        ([card(22)], "graphics_fine", "ok"),
        ([card(days=None)], "graphics_no_date", "ok"),
        ([card(), card(43)], "graphics_wrong", "warning"),
        ([card(inf="Display.inf")], "graphics_basic", "warning"),
    ],
)
def test_graphics(windows_says, cards, data, status):
    windows_says({"cards": cards})
    assert shown(drivers.check_graphics(context()))[:2] == (data, status)


# Condition of the PC


@pytest.mark.parametrize(
    ("raw", "data", "status"),
    [
        ({"batteries": 0, "full": [], "design": []}, "battery_none", "ok"),
        ({"batteries": 1, "full": [60], "design": [100]}, "battery_health", "ok"),
        ({"batteries": 1, "full": [59], "design": [100]}, "battery_health", "warning"),
        ({"batteries": 1, "full": [110], "design": [100]}, "battery_health", "ok"),
        ({"batteries": 2, "full": [90, 20], "design": [100, 100]}, "battery_health", "warning"),
    ],
)
def test_battery(windows_says, raw, data, status):
    windows_says(raw)
    assert shown(condition.check_battery(context()))[:2] == (data, status)


@pytest.mark.parametrize(
    ("plan", "data", "status"),
    [
        *((plan, data, "ok") for plan, data in condition.PLANS.items() if data != "plan_saver"),
        ("A1841308-3541-4FAB-BC81-F71556F20B4A", "plan_saver", "warning"),
        ("another", "plan_other", "ok"),
    ],
)
def test_power_plan(monkeypatch, plan, data, status):
    monkeypatch.setattr(windows, "values", lambda *args: {"ActivePowerScheme": plan})
    assert shown(condition.check_plan(context()))[:2] == (data, status)
    monkeypatch.setattr(windows, "values", lambda *args: {})
    with pytest.raises(Skipped):
        condition.check_plan(context())


@pytest.mark.parametrize(("used", "status"), ((84, "ok"), (85, "warning"), (99, "warning")))
def test_reserved_memory_is_never_critical(monkeypatch, used, status):
    gb = 1024**3
    monkeypatch.setattr(condition, "read_committed", lambda: (used * gb, 100 * gb))
    values = {"n": used, "used": used, "size": 100}
    assert shown(condition.check_committed(context())) == ("committed_use", status, values)


@pytest.mark.parametrize(("points", "status"), (([20, 50], "ok"), ([95, 49], "warning")))
def test_stability(windows_says, points, status):
    windows_says({"days": 29.8, "points": points})
    _, found, values = shown(condition.check_stability(context()))
    assert (
        found == status and values["n"] == points[-1] // 10 and values["low"] == min(points) // 10
    )


@pytest.mark.parametrize(
    ("run", "wrong"),
    [
        (kernel.check_reports, reported((None, "", 1))),
        (kernel.check_reports, reported(("a", "", 0))),
        (kernel.check_reports, reported(days="1")),
        (updates.check_failures, failed((None, 1, False))),
        (updates.check_failures, failed(("a", 1, "no"))),
        (drivers.check_drivers, {"total": 0, "drivers": []}),
        (drivers.check_drivers, {"total": 9, "drivers": [driver("a", "1")]}),
        (drivers.check_graphics, {"cards": [card(None)]}),
        (condition.check_battery, {"batteries": 1, "full": [], "design": []}),
        (condition.check_battery, {"batteries": 1, "full": [5], "design": [0]}),
        (condition.check_battery, {"batteries": None, "full": [5], "design": [5]}),
        (condition.check_stability, {"days": 0, "points": []}),
    ],
)
def test_an_answer_that_cannot_be_read_is_skipped(windows_says, run, wrong):
    windows_says(wrong)
    with pytest.raises(Skipped, match="windows_no_answer"):
        run(context())


def test_the_queries_only_read():
    queries = (kernel.QUERY, updates.FAILED, drivers.QUERY, drivers.GRAPHICS)
    for query in (*queries, condition.BATTERY, condition.STABILITY):
        words = set(re.findall(r"\b[A-Z][a-z]+-[A-Z]\w+", query)) - {"Microsoft-Windows"}
        assert words <= {
            *("Get-CimInstance", "Get-WinEvent", "Get-Date", "Group-Object", "Where-Object"),
            *("ForEach-Object", "ConvertTo-Json", "Sort-Object"),
        }


# Period, evidence and confidence


def test_the_full_mode_reads_thirty_days():
    asked = []

    def run(self, command, timeout):
        asked.append(command[-1])
        raise Skipped("windows_no_answer")

    for mode, days in MODES.items():
        fake = type("Fake", (Context,), {"run": run})(days=days)
        with pytest.raises(Skipped):
            events.check_events(fake)
        assert f"<= {days * 86_400_000}]" in asked[-1], mode


def finished(*checks, mode="full", total=None):
    result = scan.ScanResult("full", total or len(checks), list(checks), mode=mode)
    return result


def seen(name, data="connected", status="ok", **values):
    return Check(name, data, status, values)


def errors(**counts):
    values = dict.fromkeys((*events.KINDS, "other"), 0) | counts | {"days": 30}
    return seen("events", "events_found", "critical", **values)


def test_two_checks_that_see_the_same_failure_are_one_cause():
    dumps = seen("dumps", "dumps_found", "critical", n=1, last=3, days=30)
    (found,) = cause.causes(finished(errors(blue=1), dumps), {"blue": (9, 3)})
    assert (found.key, found.confidence) == ("events_blue", "confirmed")
    first, second = found.evidence
    assert first.values == {"n": 1, "days": 30, "first": 9, "last": 3}
    assert second.data == "data.dumps_found"


def test_the_confidence_goes_up_with_the_times_and_the_sources():
    def rate(*checks):
        return cause.causes(finished(*checks))[0].confidence

    assert rate(errors(off=1)) == "to_watch" and rate(errors(off=3)) == "probable"
    assert rate(errors(disk=1)) == "probable" and rate(errors(disk=3)) == "confirmed"
    values = dict(blue=0, hardware=1, graphics=0, other=0, days=30)
    reports = seen("kernel_reports", "kernel_found", "warning", **values)
    assert rate(errors(hardware=1)) == "probable"
    assert rate(errors(hardware=1), reports) == "confirmed"
    assert {root for root in cause.COMMANDS} >= cause.CONFIRMED | cause.TO_WATCH
    assert not cause.CONFIRMED & cause.TO_WATCH


def test_a_failing_disk_may_be_behind_other_failures():
    disk, *others = cause.causes(finished(errors(disk=2, blue=1, off=1)))
    assert disk.key == "events_disk" and not disk.related
    assert {other.related for other in others} == {"events_disk"}


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_new_text_exists(language):
    texts = i18n.load(language, technician=True)
    code = "".join((app.Path(explain.__file__)).read_text("utf-8"))
    for key in re.findall(r'found\.append\("(\w+)"\)', code):
        assert f"verdict.{key}" in texts
    for key in re.findall(r'\("(\w+)", \{', code):
        assert f"care.{key}" in texts
    for word in cause.CONFIDENCE:
        assert f"confidence.{word}" in texts
    assert {step.name for step in full.HISTORY} - {"kernel_reports", "dumps"} <= set(cause.COMMANDS)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (finished(seen("memory")), ["fine"]),
        (finished(seen("memory"), seen("tpm", status="skipped")), ["partial"]),
        (finished(seen("memory", status="warning")), ["fixable"]),
        (finished(seen("memory"), total=2), ["incomplete"]),
        (finished(seen("disk_health", status="warning")), ["copy_now", "fixable"]),
        (finished(seen("disk_health", status="critical")), ["copy_now", "physical"]),
        (finished(errors(disk=1)), ["copy_now"]),
        (finished(errors(hardware=1)), ["physical"]),
        (finished(seen("disk_health", status="critical"), total=2), ["copy_now", "physical"]),
        (finished(seen("memory"), mode="quick"), []),
    ],
)
def test_conclusion(result, expected):
    assert explain.explain(result, (), ()).conclusion == expected


def test_prevention_is_apart_and_only_when_there_is_a_reason():
    def advice(*checks, **options):
        return dict(explain.explain(finished(*checks, **options), (), ()).care)

    assert advice(seen("memory")) == {"backup": {}}
    assert advice(seen("memory"), mode="quick") == advice(seen("memory"), total=2) == {}
    tired = (
        seen("battery", "battery_health", n=79),
        seen("graphics", "graphics_fine", n=1, months=24),
        seen("drivers", "drivers_found", total=9, unsigned=0, old=2),
        seen("updates", "updates_known", n=0, drivers=1, optional=1, days=0),
        seen("startup", "startup_apps", n=10),
        seen("temporary", "temporary_gb", n=5),
    )
    found = advice(*tired)
    assert found.keys() == {"backup", "battery", "graphics", "drivers", "updates"} | {
        "startup",
        "temporary",
    }
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        for key, values in found.items():
            assert "{" not in texts[f"care.{key}"].format(**values)
    # What is a problem is not repeated here.
    assert "battery" not in advice(seen("battery", "battery_health", "warning", n=40))


# The two editions


def names(*args):
    return [step.name for step in tech.plan(*args)]


def test_the_mode_decides_which_checks_there_are():
    basic = {step.name for step in full.HISTORY if step.level == "basic"}
    every = {step.name for step in full.HISTORY}
    assert set(names("full", (), "basic", "full")) - set(names("full")) == basic
    whole = names("full", (), "advanced", "full")
    assert set(whole) - set(names("full", (), "advanced")) == every
    assert whole == [step.name for step in full.EVERY] and len(set(whole)) == len(whole)
    assert {name for added in tech.ADDED_FULL.values() for name in added} <= every
    assert "battery" in names("slow_pc", (), "basic", "full")
    for wrong in (("full", (), "basic", "deeper"), ("manual", ["battery"], "basic", "quick")):
        with pytest.raises(ValueError):
            tech.plan(*wrong)


@pytest.fixture
def quick_steps(monkeypatch):
    def update(shared):
        shared.facts["update_failures"] = {"failed": [(SECRET, 2)]}
        return seen("update_failures", "failures_found", "warning", n=1, most=2, fixed=0, days=30)

    steps = (Step("update_failures", update, 1, 5, mode="full"),)
    monkeypatch.setattr(full, "EVERY", steps)
    monkeypatch.setattr(tech, "HISTORY", steps)
    monkeypatch.setattr(tech, "ADVANCED", ())
    monkeypatch.setattr(tech, "FULL", ())


def test_the_client_does_the_full_scan_without_causes_or_names(quick_steps, tmp_path):
    api = app.Api(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    api.start_scan("slow_pc", "full")
    api._session.wait()
    found = api.result()
    assert found["mode"] == "full" and found["to_review"] == 1
    api.save_report()
    (saved,) = (tmp_path / "reports").iterdir()
    html = saved.read_text("utf-8")
    texts = i18n.load("en")
    assert texts["mode.full_scan"] in html and texts["check.update_failures"] in html
    assert SECRET not in html + json.dumps(found) + json.dumps(api.progress())
    technician = i18n.load("en", technician=True)
    for key in ("update_failures.title", "update_failures.why", "verdict.fixable"):
        assert technician[key] not in html and key not in texts


def test_the_technician_sees_the_names_the_conclusion_and_the_evidence(quick_steps, tmp_path):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    assert api.set_mode("full")["ok"] and not api.set_mode("deeper")["ok"]
    assert settings.load(api._path)[0].mode == api.home()["mode"] == "full"
    api.start_checks("full", [])
    api._session.wait()
    found = api.explain()
    assert found["updates"] == [(SECRET, 2)] and found["conclusion"] == ["fixable"]
    (root,) = found["causes"]
    assert root["confidence"] == "confirmed" and root["evidence"][0]["values"]["most"] == 2
    json.dumps(found)
    html = report.render(api._session.result, i18n.load("en"), "en", Identity(), "x")
    assert SECRET not in html


def test_the_terminal_shows_the_full_mode(quick_steps, tmp_path):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(reports_folder=str(tmp_path / "reports")), path)
    options = ["scan", "full", "--mode", "full", "--save"]
    done = CliRunner().invoke(cli.build(path), options)
    assert done.exit_code == 0, done.output
    texts = i18n.load("en", technician=True)
    keys = ("root.conclusion", "verdict.fixable", "confidence.confirmed", "root.evidence")
    for key in (*keys, "root.care", "care.backup", "update_failures.title"):
        assert texts[key] in done.output, key
    assert SECRET in done.output
    (saved,) = (tmp_path / "reports").iterdir()
    assert SECRET not in saved.read_text("utf-8")
    assert settings.load(path)[0].mode == "quick"


def test_the_client_opens_again_with_the_same_choice(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(admin, "open_again", lambda *args: bool(asked.append(args)))
    api = app.Api(tmp_path / "settings.json", tmp_path, "es", "light")
    with pytest.raises(PermissionError):
        api.ask_permission("slow_pc")
    api.accept()
    assert api.ask_permission("slow_pc") is False and api.boot()["chosen"]["symptom"] == ""
    ((code, options),) = asked
    compile(code, "window", "exec")
    opened = []

    def run(make_api, language):
        opened.append(make_api(None))
        return 0

    monkeypatch.setattr(app, "run", run)
    monkeypatch.setattr(app.crash, "start_log", lambda folder: None)
    monkeypatch.setattr(app.settings, "default_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(sys, "argv", ["x", *options])
    assert app.main() == 0
    boot = opened[0].boot()
    assert boot["chosen"] == {"symptom": "slow_pc", "mode": "full"}
    assert (boot["language"], boot["theme"]) == ("es", "light")


def test_this_pc_answers():
    """The clean Windows of GitHub may not have all the data, but nothing can fail inside."""
    session = scan.ScanSession("full", full.HISTORY, mode="full")
    session.wait(120)
    assert session.result.complete and not session.result.problems
    for check in session.result.checks:
        reasons = ("windows_no_answer", "too_long", "needs_admin")
        assert check.status != "skipped" or check.data in reasons
        if check.status != "skipped":
            shown(check)
