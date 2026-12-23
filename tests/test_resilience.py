"""Regression cases for partial data, cancellation, consent and simultaneous writes."""

import json
import logging
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from cruzdiag import (
    app,
    crash,
    device,
    disk,
    health,
    i18n,
    last_report,
    network,
    performance,
    report,
    scan,
    settings,
    startup,
    storage,
    tech,
    windows,
)
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Context, Skipped, Step


def good(context):
    return Check("adapter", "connected", "ok")


def test_expired_step_cannot_change_later_results():
    stopped = threading.Event()

    def late(context):
        if context.cancel.wait(2):
            context.facts["late"] = True
            stopped.set()
        return good(context)

    def next_step(context):
        assert stopped.wait(1) and not context.cancel.is_set()
        assert "late" not in context.facts
        return Check("web", "connected", "ok")

    session = scan.ScanSession(
        "no_internet", (Step("adapter", late, 1, 0.1), Step("web", next_step, 1, 3))
    )
    session.wait()
    assert [c.data for c in session.result.checks] == ["too_long", "connected"]
    assert not session.facts and session.progress()["seconds_left"] == 0


def test_bad_return_and_broken_reporter_do_not_stop_scan(caplog):
    def broken(error, step):
        raise OSError("private")

    steps = Step("web", lambda context: None, 1, 2), Step("adapter", good, 1, 2)
    session = scan.ScanSession("no_internet", steps, broken)
    session.wait()
    assert [c.data for c in session.result.checks] == ["check_failed", "connected"]
    assert "report failed" in caplog.text and "private" not in caplog.text


def test_last_correction_failure_is_incomplete(tmp_path):
    def fail(checks):
        checks.clear()
        raise ValueError

    session = scan.ScanSession(
        "no_internet", (Step("adapter", good, 1, 2, after=fail),), crash.CrashLog(tmp_path).record
    )
    session.wait()
    assert len(session.result.checks) == 1 and not session.result.complete


def test_a_network_failure_never_blocks_an_independent_step():
    steps = (
        Step("dns", lambda c: Check("dns", "names_found", "critical"), 1, 1, True),
        Step("adapter", good, 1, 1),
    )
    session = scan.ScanSession("manual", steps)
    session.wait()
    assert [c.status for c in session.result.checks] == ["critical", "ok"]


def test_consent_precedes_even_the_first_process_snapshot(tmp_path, monkeypatch):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path)
    monkeypatch.setattr(tech.processes, "Usage", lambda: pytest.fail("Read without consent"))
    with pytest.raises(PermissionError):
        api.start_checks("slow_pc", [])


def test_cancel_and_save_while_running(tmp_path, monkeypatch):
    api = app.Api(tmp_path / "settings.json", tmp_path)
    api.accept()
    entered = threading.Event()

    def wait(context):
        entered.set()
        context.cancel.wait(3)
        return good(context)

    monkeypatch.setitem(scan.PLANS, "no_internet", (Step("adapter", wait, 1, 5),))
    api.start_scan("no_internet")
    assert entered.wait(1)
    assert not api.save_report()["ok"]
    assert not api.cancel_scan()["complete"]
    assert api.save_report()["ok"]


def test_startup_snapshot_is_taken_once_and_kept_private(tmp_path, monkeypatch):
    reads = []
    monkeypatch.setattr(startup, "names", lambda: reads.append(1) or ["private.exe"])
    api = tech.TechApi(tmp_path / "settings.json", tmp_path)
    api.accept()
    api.start_checks("manual", ["startup"])
    api._session.wait()
    assert api.explain()["startup"] == ["private.exe"]
    assert reads == [1] and "private.exe" not in api.preview() + str(api.result())


@pytest.mark.parametrize("values", [{"n": True}, {"n": -1}, {"n": ["private"]}, {"drive": "?"}])
def test_invalid_values_cannot_enter_a_report(values):
    with pytest.raises(ValueError):
        Check("memory", "memory_use", "ok", values)


@pytest.mark.parametrize("total, available", [(0, 0), (100, -1), (100, 101)])
def test_inconsistent_memory_is_not_a_diagnosis(monkeypatch, total, available):
    monkeypatch.setattr(
        performance.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=total, available=available),
    )
    with pytest.raises(Skipped):
        performance.check_memory(Context())


@pytest.mark.parametrize(
    "raw",
    [
        {"Size": 10, "FreeSpace": 11, "DeviceID": "C:"},
        {"Size": 10, "FreeSpace": -1, "DeviceID": "C:"},
        {"Size": 10, "FreeSpace": 1, "DeviceID": "C:private"},
    ],
)
def test_bad_disk_data_is_skipped(raw, monkeypatch):
    data = {"drives": [raw], "disks": [], "partitions": [], "physical": []}
    monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(data))
    with pytest.raises(Skipped):
        disk.check_windows_disk(Context())


def test_false_as_text_cannot_trigger_a_disk_failure(monkeypatch):
    raw = {"disks": [], "wear": [], "predicted": [{"PredictFailure": "False"}]}
    monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))
    with pytest.raises(Skipped):
        windows.read(Context(), "health", "", health.summarize)


def test_registry_access_denied_is_not_end_of_list(monkeypatch):
    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    def denied(key, number):
        if number:
            raise PermissionError(5, "denied")
        return "first"

    monkeypatch.setattr(windows.winreg, "OpenKey", lambda *args: Key())
    monkeypatch.setattr(windows.winreg, "EnumKey", denied)
    with pytest.raises(Skipped):
        windows.keys(0, "")


def test_partial_powershell_output_with_failure_is_not_read():
    with pytest.raises(Skipped, match="windows_no_answer"):
        windows.read(Context(), "test", "Write-Output '{}'; exit 3", dict)


@pytest.mark.parametrize("reachable", [True, False])
def test_tcp_fallback_when_ping_is_missing(monkeypatch, reachable):
    def missing(*args):
        raise Skipped("windows_no_answer")

    monkeypatch.setattr(network, "ping", missing)
    monkeypatch.setattr(network, "connects", lambda ip: reachable)
    if reachable:
        assert network.check_internet_ip(Context()).data == "tcp_connected"
    else:
        with pytest.raises(Skipped):
            network.check_internet_ip(Context())


def test_parallel_saves_with_the_same_name_keep_every_report(tmp_path):
    result = scan.ScanResult("slow_pc", 0)
    with ThreadPoolExecutor(6) as pool:
        paths = list(
            pool.map(lambda i: report.save(str(i), result, tmp_path, Identity()), range(15))
        )
    assert [p.read_text() for p in paths] == [str(i) for i in range(15)]
    assert set(tmp_path.iterdir()) == set(paths)


def test_a_folder_without_permission_fails_at_once(tmp_path):
    """Real Windows permissions: a simulated error would not show a program that hangs."""
    folder, errors = tmp_path / "denied", []
    folder.mkdir()
    everyone = "*S-1-1-0"

    def save():
        for write in (
            lambda: storage.save_new("x", folder, "report", ".html"),
            lambda: storage.replace(folder / "settings.json", "x"),
        ):
            try:
                write()
            except OSError as error:
                errors.append(type(error))

    icacls = str(windows.SYSTEM / "icacls.exe")
    subprocess.run([icacls, folder, "/deny", f"{everyone}:(WD)"], check=True, capture_output=True)
    try:
        worker = threading.Thread(target=save, daemon=True)
        worker.start()
        worker.join(5)
        assert errors == [PermissionError, PermissionError]
    finally:
        subprocess.run([icacls, folder, "/remove:d", everyone], check=True, capture_output=True)
    assert not list(folder.iterdir())


def test_only_a_brief_sharing_violation_is_retried(tmp_path, monkeypatch):
    original, calls = storage.os.replace, []

    def busy(source, target):
        calls.append(1)
        if len(calls) == 1:
            error = PermissionError()
            error.winerror = 32
            raise error
        original(source, target)

    monkeypatch.setattr(storage.os, "replace", busy)
    path = tmp_path / "settings.json"
    storage.replace(path, "new")
    assert path.read_text() == "new" and len(calls) == 2


def test_repeated_save_from_the_window_writes_one_file(tmp_path):
    api = app.Api(tmp_path / "settings.json", tmp_path)
    api.accept()
    api._session = scan.ScanSession("no_internet", (Step("adapter", good, 1, 1),))
    api._session.wait()
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda i: api.save_report(), range(8)))
    assert all(answer == answers[0] and answer["ok"] for answer in answers)
    assert len(list(tmp_path.glob("*.html"))) == 1


@pytest.mark.parametrize(
    "corrupt",
    [
        {"symptom": "unknown"},
        {"complete": "no"},
        {"counts": {"critical": -1, "warning": 0, "skipped": 0}},
    ],
)
def test_corrupt_last_report_does_not_break_home(tmp_path, corrupt):
    path = tmp_path / "report.html"
    path.touch()
    last_report.remember(scan.ScanResult("slow_pc", 0), path, tmp_path)
    file = tmp_path / "last_report.json"
    file.write_text(json.dumps(json.loads(file.read_text()) | corrupt))
    assert last_report.read(tmp_path) is None


@pytest.mark.parametrize("site", ["a..test", "a.test:0", "a.test:", "a-.test", "a\nb.test"])
def test_invalid_sites_are_not_silently_changed(site):
    with pytest.raises(ValueError):
        settings.clean_site(site)


def test_sample_and_cached_texts_are_independent():
    texts = i18n.load("en")
    texts.clear()
    session = scan.ScanSession("no_audio", scan.PC_SAMPLE[:1])
    session.wait()
    assert session.result.sample and session.result.complete
    assert i18n.load("en")["app.sample"] in report.render(
        session.result, i18n.load("en"), "en", Identity()
    )


def test_only_status_and_time_are_logged_for_device_parts(caplog):
    caplog.set_level(logging.INFO, "cruzdiag")
    fact = device.Fact("device.user", "device.is", {"name": "private"})
    device.read(parts=(("device.user", lambda context: [fact]),))
    assert "device device.user: ok in" in caplog.text and "private" not in caplog.text


def test_default_settings_path_and_folder_dialog(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "user_config_path", lambda *a, **k: tmp_path)
    assert settings.default_path() == tmp_path / "settings.json"

    def choose(mode, directory):
        assert directory == str(tmp_path)
        return [str(tmp_path)]

    monkeypatch.setattr(tech.webview, "windows", [SimpleNamespace(create_file_dialog=choose)])
    assert tech.ask_folder(tmp_path) == str(tmp_path)


def test_window_and_crash_folder_on_both_success_and_error(tmp_path, monkeypatch):
    api = app.Api(tmp_path / "settings.json", tmp_path)
    monkeypatch.setattr(app.webview, "create_window", lambda title, url, **kw: kw)
    assert app.create_window(api)["background_color"] == app.background("dark")
    monkeypatch.setattr(app.os, "startfile", lambda path: None)
    assert api.open_crashes()["ok"]

    def denied(path):
        raise PermissionError(5, "denied")

    monkeypatch.setattr(app.os, "startfile", denied)
    assert not api.open_crashes()["ok"]
