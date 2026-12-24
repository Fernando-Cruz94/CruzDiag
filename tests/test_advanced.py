"""Advanced level and administrator permission. Every disk and every answer is invented."""

import json

import pytest
from typer.testing import CliRunner

from cruzdiag import admin, app, cause, cli, health, i18n, report, scan, settings, tech, temporary
from cruzdiag.identity import Identity
from cruzdiag.model import Context, Skipped

SATA, USB = 11, 7


def answer(*disks, predicted=()):
    """What Windows gives. Each disk is (health, wear, bus)."""
    return {
        "disks": [{"DeviceId": str(n), "Health": d[0], "Bus": d[2]} for n, d in enumerate(disks)],
        "wear": [{"DeviceId": str(n), "Wear": d[1]} for n, d in enumerate(disks)],
        "predicted": [{"PredictFailure": value} for value in predicted],
    }


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setattr(admin, "is_admin", lambda: True)


def check(monkeypatch, raw):
    monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))
    found = health.check_disk_health(Context())
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        assert str(found.values["n"]) in texts[f"data.{found.data}"].format(**found.values)
    return found.data, found.status, found.values["n"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (answer((0, 3, SATA), (0, None, SATA)), ("disks_healthy", "ok", 2)),
        (answer((0, 89, SATA)), ("disks_healthy", "ok", 1)),
        (answer((0, 90, SATA)), ("disk_worn", "warning", 90)),
        (answer((1, 95, SATA)), ("disk_degraded", "warning", 1)),
        (answer((2, 0, SATA), (1, 0, SATA)), ("disk_failing", "critical", 1)),
        (answer((0, 0, SATA), predicted=(False, True)), ("disk_failing", "critical", 1)),
        # The same disk in both sources is only counted once.
        (answer((2, 0, SATA), predicted=(True,)), ("disk_failing", "critical", 1)),
        # An external disk is not a part of this PC.
        (answer((0, 0, SATA), (2, 99, USB)), ("disks_healthy", "ok", 1)),
    ],
)
def test_the_worst_disk_is_shown(allowed, monkeypatch, raw, expected):
    assert check(monkeypatch, raw) == expected


def test_what_the_disks_do_not_say_is_skipped(allowed, monkeypatch):
    for raw, reason in (
        (answer((5, None, SATA)), "health_unknown"),
        (answer(), "health_unknown"),
        ({}, "windows_no_answer"),
    ):
        with pytest.raises(Skipped, match=reason):
            check(monkeypatch, raw)


def test_disk_answers_that_make_no_sense_are_not_used():
    for raw in (answer((0, -1, SATA)), answer((0, "3", SATA)), answer(("0", 3, SATA))):
        with pytest.raises(ValueError):
            health.summarize(raw)


def test_without_permission_it_is_skipped_and_windows_is_not_asked(monkeypatch):
    monkeypatch.setattr(admin, "is_admin", lambda: False)
    monkeypatch.setattr(Context, "run", None)
    session = scan.ScanSession("slow_pc", (health.STEP,))
    session.wait()
    (found,) = session.result.checks
    assert (found.data, found.status) == ("needs_admin", "skipped")
    assert not session.result.problems
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        html = report.render(session.result, texts, language, Identity())
        assert texts["check.disk_health"] in html and texts["data.needs_admin"] in html


def test_the_query_only_reads():
    words = {word for word in health.QUERY.replace("(", " ").split() if "-" in word[1:]}
    assert {word for word in words if word[0].isupper()} == {
        "Get-PhysicalDisk",
        "Get-StorageReliabilityCounter",
        "Get-CimInstance",
        "Select-Object",
        "ConvertTo-Json",
    }


def names(*args):
    return [step.name for step in tech.plan(*args)]


def test_the_level_decides_which_checks_there_are():
    every = ["disk_health", "events", "services", "devices", "updates"]
    every += ["antivirus", "firewall", "bitlocker", "tpm", "bios"]
    added = {
        "full": every,
        "slow_pc": ["disk_health", "events", "antivirus"],
        "apps_closing": ["events", "services"],
        "no_internet": ["devices", "antivirus", "firewall"],
        "no_audio": ["devices"],
        "low_disk": [],
    }
    for symptom, extra in added.items():
        assert names(symptom, (), "advanced") == [*extra, *names(symptom)]
    assert names("manual", ["disk_health"], "advanced") == ["disk_health"]
    with pytest.raises(ValueError):
        tech.plan("manual", ["disk_health"])


def test_every_advanced_check_has_its_texts_and_its_cause():
    for language in i18n.LANGUAGES:
        texts = i18n.load(language)
        for step in tech.ADVANCED:
            for key in (f"check.{step.name}", f"doing.{step.name}"):
                assert key in texts
            # The BIOS is only information, so it is never the cause of anything.
            found = any(k.split("_")[0] == step.name.split("_")[0] for k in cause.COMMANDS)
            assert found is (step.name != "bios")
    assert {name for added in tech.ADDED.values() for name in added} <= {
        step.name for step in tech.ADVANCED
    }


@pytest.fixture
def api(tmp_path):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    return api


def test_the_level_is_remembered_and_changes_home(api):
    def slow():
        return next(row for row in api.home()["symptoms"] if row["name"] == "slow_pc")

    before = slow()
    assert api.set_level("advanced")["ok"] and not api.set_level("expert")["ok"]
    after = slow()
    assert (before["level"], after["level"]) == ("basic", "advanced")
    assert after["seconds"] > before["seconds"] and "disk_health" in after["steps"]
    assert api.home()["level"] == settings.load(api._path)[0].level == "advanced"


def test_the_window_only_closes_when_the_new_one_opens(api, monkeypatch):
    closed = []

    class Timer:
        def __init__(self, seconds, work):
            self.start = work

    class Window:
        def destroy(self):
            closed.append(1)

    monkeypatch.setattr(tech.app.threading, "Timer", Timer)
    monkeypatch.setattr(tech.app.webview, "windows", [Window()])
    for opened in (False, True):
        monkeypatch.setattr(admin, "open_again", lambda code, opened=opened: opened)
        assert api.restart_as_admin() is opened and closed == [1] * opened


@pytest.mark.parametrize(("code", "opened"), ((42, True), (5, False), (None, False)))
def test_windows_is_asked_to_open_it_as_administrator(monkeypatch, code, opened):
    asked = []

    class Shell:
        @staticmethod
        def ShellExecuteW(*args):
            asked.append((args, admin.os.environ[admin.RESET]))
            return code

    monkeypatch.setattr(admin.ctypes, "windll", type("Dll", (), {"shell32": Shell}))
    assert admin.open_again(tech.WINDOW) is opened
    ((_, verb, program, arguments, *_), reset) = asked[0]
    assert verb == "runas" and program.endswith("pythonw.exe") and reset == "1"
    assert admin.RESET not in admin.os.environ
    compile(arguments.removeprefix('-c "').removesuffix('"'), "window", "exec")
    monkeypatch.setattr(admin.sys, "frozen", True, raising=False)
    assert admin.command(tech.WINDOW) == (admin.sys.executable, "")
    options = ["--symptom", "slow_pc", "--mode", "full"]
    assert admin.command(app.WINDOW, options) == (admin.sys.executable, " ".join(options))
    with pytest.raises(ValueError):
        admin.command(app.WINDOW, ['x" & calc'])


def test_the_terminal_option_wins_over_the_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(admin, "is_admin", lambda: False)
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(level="advanced"), path)

    def shown(*options):
        # One quick check is enough besides the advanced one.
        monkeypatch.setitem(scan.PLANS, "slow_pc", (temporary.STEP,))
        monkeypatch.setitem(tech.ADDED, "slow_pc", ("disk_health",))
        done = CliRunner().invoke(cli.build(path), ["scan", "slow-pc", *options])
        assert done.exit_code == 0, done.output
        return "Needs CruzDiag open as administrator" in done.output

    assert shown() and not shown("--level", "basic") and shown("--level", "advanced")
    assert settings.load(path)[0].level == "advanced"


def test_reopening_restores_the_environment_even_on_error(monkeypatch):
    class Shell:
        @staticmethod
        def ShellExecuteW(*args):
            raise OSError

    monkeypatch.setenv(admin.RESET, "0")
    monkeypatch.setattr(admin.ctypes, "windll", type("Dll", (), {"shell32": Shell}))
    with pytest.raises(OSError):
        admin.open_again(tech.WINDOW)
    assert admin.os.environ[admin.RESET] == "0"
