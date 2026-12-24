"""Restart, services, devices, errors and updates of Windows. Every answer is invented.

Only the last test reads this PC.
"""

import json
import re

import psutil
import pytest
from typer.testing import CliRunner

from cruzdiag import (
    cause,
    cli,
    devices,
    events,
    i18n,
    report,
    restart,
    scan,
    services,
    settings,
    tech,
    updates,
    windows,
)
from cruzdiag.identity import Identity
from cruzdiag.model import Context, Skipped

POWER = "Microsoft-Windows-Kernel-Power"
WHEA = "Microsoft-Windows-WHEA-Logger"
BLUE = "Microsoft-Windows-WER-SystemErrorReporting"
SECRET = "Headphones of Secret"


@pytest.fixture
def windows_says(monkeypatch):
    def say(raw):
        monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))

    return say


def shown(check):
    """The result, once its text has been filled in the two languages."""
    for language in i18n.LANGUAGES:
        text = i18n.load(language, technician=True)[f"data.{check.data}"].format(**check.values)
        assert "{" not in text
        numbers = {int(number) for number in re.findall(r"\d+", text)}
        assert numbers >= set(check.values.values())
    return check.data, check.status, check.values


# Restart


@pytest.mark.parametrize("pending", (*restart.KEYS, None))
def test_a_pending_restart_is_a_warning(monkeypatch, pending):
    monkeypatch.setattr(windows, "exists", lambda root, path: path == pending)
    expected = ("restart_pending", "warning") if pending else ("restart_none", "ok")
    assert shown(restart.check_restart(Context()))[:2] == expected


def test_a_key_that_windows_does_not_let_read_is_skipped(monkeypatch):
    def refuse(*args):
        raise PermissionError(5, "no")

    assert not windows.exists(windows.winreg.HKEY_CURRENT_USER, r"Software\CruzDiag-not-here")
    assert windows.exists(windows.winreg.HKEY_CURRENT_USER, "Software")
    monkeypatch.setattr(windows.winreg, "OpenKey", refuse)
    with pytest.raises(Skipped, match="windows_no_answer"):
        restart.check_restart(Context())


# Services


def ask(monkeypatch, **different):
    def answer(name):
        found = different.get(name, ("running", "automatic"))
        if isinstance(found, Exception):
            raise found
        return (f"Service {name}", *found)

    monkeypatch.setattr(services, "ask", answer)
    context = Context()
    return shown(services.check_services(context)), services.problems(context.facts)


def test_only_the_services_that_matter_count(monkeypatch):
    total = len(services.RUNNING) + len(services.ON_DEMAND)
    fine = ("services_fine", "ok", {"n": total})
    assert ask(monkeypatch) == (fine, [])
    # Windows starts this one when it needs it, and the other is starting now.
    calm = {"wuauserv": ("stopped", "manual"), "Dnscache": ("start_pending", "automatic")}
    assert ask(monkeypatch, **calm) == (fine, [])
    found, names = ask(monkeypatch, wuauserv=("stopped", "disabled"))
    assert found == ("services_wrong", "warning", {"stopped": 0, "off": 1})
    assert names == [("Service wuauserv", "disabled")]
    both = {"wuauserv": ("stopped", "disabled"), "Winmgmt": ("stopped", "automatic")}
    assert ask(monkeypatch, **both)[0] == ("services_wrong", "critical", {"stopped": 1, "off": 1})


def test_a_removed_service_is_a_problem_and_a_refusal_is_skipped(monkeypatch):
    found, names = ask(monkeypatch, BITS=psutil.NoSuchProcess(0))
    assert found[1] == "warning" and names == [("BITS", "disabled")]
    with pytest.raises(Skipped, match="windows_no_answer"):
        ask(monkeypatch, BITS=psutil.AccessDenied())


# Devices


def device(code, name="Printer", text=""):
    return {"Name": name, "Code": code, "Id": text}


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], ("devices_fine", "ok", {"off": 0})),
        # Turned off on purpose, not connected and ready to be unplugged.
        ([device(22), device(45), device(47)], ("devices_fine", "ok", {"off": 1})),
        (
            [device(28, None), device(43), device(22)],
            ("devices_wrong", "warning", {"n": 2, "driver": 1, "off": 1}),
        ),
    ],
)
def test_devices_with_an_error(windows_says, rows, expected):
    windows_says({"devices": rows})
    assert shown(devices.check_devices(Context())) == expected


@pytest.mark.parametrize(
    ("text", "model"),
    [
        (r"PCI\VEN_10DE&DEV_2684&SUBSYS_1 PCI\VEN_10DE&DEV_2684\4&SERIAL", "VEN_10DE&DEV_2684"),
        (r"USB\VID_046d&PID_c52b&REV_1 USB\VID_046D&PID_C52B\SERIAL", "VID_046D&PID_C52B"),
        (r" ACPI\INT34C5\3&SERIAL", "INT34C5"),
        (r" ROOT\IMAGE\0000", r"ROOT\IMAGE"),
        # The rest of a Bluetooth device is its MAC address.
        (r"BTHENUM\Dev_0A1B2C3D4E5F BTHENUM\Dev_0A1B2C3D4E5F\7&1", ""),
    ],
)
def test_only_the_maker_and_the_model_of_a_device_are_kept(text, model):
    found = devices.summarize({"devices": [device(28, None, text)]})
    assert found["devices"] == [("", 28, model)]


# Errors


def log(*groups, blue=0, days=100.5):
    keys = ("Source", "Id", "Level", "Count")
    rows = [dict(zip(keys, g, strict=True)) | {"First": 5, "Last": 2} for g in groups]
    return {"days": days, "blue": blue, "groups": rows}


NOISE = (
    ("Microsoft-Windows-DistributedCOM", 10010, 2, 82),
    ("Service Control Manager", 7000, 2, 9),
)


def test_a_healthy_pc_has_unclassified_errors_and_no_problem(windows_says):
    windows_says(log(*NOISE, days=3.2))
    context = Context()
    found = shown(events.check_events(context))
    assert found == ("events_none", "ok", {"other": 91, "days": 3})
    assert events.unclassified(context.facts)[0] == ("Microsoft-Windows-DistributedCOM (10010)", 82)


@pytest.mark.parametrize(
    ("raw", "status", "found"),
    [
        (log(("disk", 7, 2, 3), *NOISE), "critical", {"disk": 3, "other": 91}),
        (log(("disk", 52, 3, 1), ("Ntfs", 55, 2, 1)), "critical", {"disk": 2}),
        (log((WHEA, 18, 2, 1)), "critical", {"hardware": 1}),
        (log(("storahci", 129, 3, 4), ("disk", 153, 3, 1)), "warning", {"slow": 5}),
        (log((POWER, 41, 1, 1), ("EventLog", 6008, 2, 1)), "warning", {"off": 1}),
        # The three lines are the same blue screen, and it is not another shutdown.
        (
            log((BLUE, 1001, 2, 1), (POWER, 41, 1, 1), ("EventLog", 6008, 2, 1), blue=1),
            "critical",
            {"blue": 1},
        ),
        # Without a memory dump, only the code of event 41 tells it.
        (log((POWER, 41, 1, 3), blue=2), "critical", {"blue": 2, "off": 1}),
        # The same numbers in other sources mean something else.
        (log(("Something", 7, 2, 1), ("Something", 41, 2, 1)), "ok", {"other": 2}),
        (log(("Something", 129, 3, 9), (WHEA, 17, 3, 9)), "ok", {}),
    ],
)
def test_the_catalog_says_which_errors_matter(windows_says, raw, status, found):
    windows_says(raw)
    check = events.check_events(Context())
    assert shown(check)[1] == status
    assert {k: v for k, v in check.values.items() if v and k != "days"} == found


def test_each_kind_of_error_has_its_own_cause(windows_says):
    windows_says(log((POWER, 41, 1, 1), ("disk", 7, 2, 1), ("disk", 153, 3, 1)))
    session = scan.ScanSession("full", (events.STEP,))
    session.wait()
    causes = cause.causes(session.result)
    assert [(c.key, c.status) for c in causes] == [
        ("events_disk", "critical"),
        ("events_slow", "warning"),
        ("events_off", "warning"),
    ]
    assert {f"events_{kind}" for kind in events.KINDS} <= cause.COMMANDS.keys()


# Updates


def update(kind, optional=False):
    return {"Type": kind, "Optional": optional}


@pytest.mark.parametrize(
    ("rows", "days", "status", "n"),
    [
        ([], 0, "ok", 0),
        ([update(2), update(1, True)], 30, "ok", 0),
        ([update(1), update(2)], 0, "warning", 1),
        ([], 31, "warning", 0),
        ([], -1, "ok", 0),
        ([], None, "ok", 0),
        ([update(1)], None, "warning", 1),
        ([], 46_000, "ok", 0),  # The date that Windows gives when there is none.
    ],
)
def test_updates(windows_says, rows, days, status, n):
    windows_says({"updates": rows, "days": days})
    data, found, values = shown(updates.check_updates(Context()))
    assert (found, values["n"]) == (status, n)
    assert (data == "updates_no_date") == (days is None or days > updates.NEVER)


def test_updates_are_asked_without_connecting():
    assert "$s.Online = $false" in updates.QUERY
    assert not re.search(r"Download|Install\(|Online = \$true|DetectNow", updates.QUERY)


# All of them


@pytest.mark.parametrize(
    ("run", "wrong"),
    [
        (devices.check_devices, {"devices": [device("28")]}),
        (devices.check_devices, {"devices": [device(28, 5)]}),
        (events.check_events, log((None, 7, 2, 1))),
        (events.check_events, log(("disk", 7, 2, -1))),
        (events.check_events, log(blue=None)),
        (events.check_events, log(days=None)),
        (updates.check_updates, {"updates": [update(3)], "days": 1}),
        (updates.check_updates, {"updates": [], "days": "1"}),
        (updates.check_updates, {}),
    ],
)
def test_an_answer_that_cannot_be_read_is_skipped(windows_says, run, wrong):
    windows_says(wrong)
    context = Context()
    with pytest.raises(Skipped, match="windows_no_answer"):
        run(context)
    assert devices.problems(context.facts) == events.unclassified(context.facts) == []


@pytest.mark.parametrize("module", (devices, events, updates))
def test_the_queries_only_read(module):
    words = set(re.findall(r"\b[A-Z][a-z]+-[A-Z]\w+", module.QUERY))
    assert words - {"Microsoft-Windows", "Kernel-Power"} <= {
        "Get-CimInstance",
        "Get-WinEvent",
        "Get-Date",
        "New-Object",
        "Group-Object",
        "Where-Object",
        "Select-Object",
        "ForEach-Object",
        "ConvertTo-Json",
    }


FOUND = {
    "devices": [device(28, SECRET, r"USB\VID_046D&PID_C52B")],
    **log(("Secret-Source", 5, 2, 7)),
}


@pytest.fixture
def advanced(monkeypatch, windows_says):
    """The full diagnosis with only two of the advanced checks."""
    windows_says(FOUND)
    monkeypatch.setattr(tech, "FULL", ())
    monkeypatch.setattr(tech, "ADVANCED", (events.STEP, devices.STEP))


def test_the_names_are_on_screen_and_never_in_the_report(advanced, tmp_path):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    api.set_level("advanced")
    api.start_checks("full", [])
    api._session.wait()
    found = api.explain()
    assert found["devices"] == [(SECRET, 28, "VID_046D&PID_C52B")] and found["services"] == []
    assert found["events"] == [("Secret-Source (5)", 7)]
    hidden = json.dumps(api.progress()) + json.dumps(api._session.result.to_dict())
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        hidden += report.render(api._session.result, texts, language, Identity(), "Full")
    assert "devices_wrong" in hidden and "Secret" not in hidden and "046D" not in hidden


def test_the_terminal_shows_them_too(advanced, tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(reports_folder=str(tmp_path / "reports")), path)
    monkeypatch.setitem(scan.PLANS, "apps_closing", ())
    monkeypatch.setitem(tech.ADDED, "apps_closing", ("events", "devices"))
    options = ["scan", "apps-closing", "--level", "advanced", "--save"]
    done = CliRunner().invoke(cli.build(path), options)
    assert done.exit_code == 0, done.output
    for text in (SECRET, "Code 28", "VID_046D&PID_C52B", "Secret-Source (5)"):
        assert text in done.output
    (saved,) = (tmp_path / "reports").iterdir()
    html = saved.read_text("utf-8")
    # The report says what fails, but never the name of a device: it can have a personal name.
    assert "Secret-Source (5)" in html and "046D" in html and SECRET not in html


def test_this_pc_answers():
    """The clean Windows of GitHub may not have all the data, but nothing can fail inside."""
    session = scan.ScanSession("full", (*tech.ADVANCED[1:], restart.STEP))
    session.wait(120)
    assert session.result.complete and not session.result.problems
    for check in session.result.checks:
        assert check.status != "skipped" or check.data in ("windows_no_answer", "too_long")
        shown(check)
