"""The load is simulated, except in the last test, which reads this PC."""

import json
import time
from types import SimpleNamespace

import pytest

from cruzdiag import i18n, performance, report, scan
from cruzdiag.identity import Identity
from cruzdiag.model import Context, Skipped

GB = performance.GB


@pytest.fixture
def load(monkeypatch):
    """Sets the memory and the processor in use."""

    def use(memory=30.0, processor=10.0, total=16 * GB):
        available = round(total * (100 - memory) / 100)
        readings = iter([99.0, processor])  # The first reading must be ignored.
        monkeypatch.setattr(performance, "SECONDS", 0)
        monkeypatch.setattr(
            performance.psutil,
            "virtual_memory",
            lambda: SimpleNamespace(total=total, available=available),
        )
        monkeypatch.setattr(performance.psutil, "cpu_percent", lambda: next(readings))

    return use


LIMITS = [(0, "ok"), (84.9, "ok"), (85, "warning"), (94.9, "warning"), (95, "critical")]


@pytest.mark.parametrize(("percent", "status"), [*LIMITS, (100, "critical")])
def test_limits(load, percent, status):
    load(memory=percent, processor=percent, total=1000 * GB)
    for run in (performance.check_memory, performance.check_processor):
        found = run(Context())
        assert (found.status, found.values["n"]) == (status, int(percent))
        i18n.load("en")[f"data.{found.data}"].format(**found.values)


def test_memory_shows_the_size_people_know(load):
    load(memory=50, total=int(15.7 * GB))  # Windows keeps a part of the 16 GB.
    assert performance.check_memory(Context()).values == {"n": 50, "free": 7, "size": 16}


@pytest.mark.parametrize("name", ["virtual_memory", "cpu_percent"])
def test_windows_without_data_is_skipped(load, monkeypatch, name):
    def refused():
        raise OSError("no data")

    load()
    monkeypatch.setattr(performance.psutil, name, refused)
    run = performance.check_memory if name == "virtual_memory" else performance.check_processor
    with pytest.raises(Skipped, match="windows_no_answer"):
        run(Context())


def test_every_problem_is_shown_and_none_hides_another(load, monkeypatch):
    monkeypatch.setattr(performance.startup, "names", lambda: [])
    raw = {
        "drives": [{"DeviceID": "C:", "Size": 500 * GB, "FreeSpace": GB}],
        "partitions": [{"DiskNumber": 0, "Letter": "C"}],
        "disks": [{"Number": 0, "BusType": 11}],
        "physical": [{"DeviceId": "0", "MediaType": 3, "BusType": 11}],
    }
    monkeypatch.setattr(performance.restart.windows, "exists", lambda root, path: False)
    monkeypatch.setenv("SYSTEMDRIVE", "C:")
    monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))
    load(memory=90, processor=97)
    session = scan.ScanSession("slow_pc")
    session.wait()
    result = session.result
    assert [(c.name, c.status) for c in result.checks[:6]] == [
        ("windows_disk", "critical"),
        ("disk_type", "ok"),
        ("startup", "ok"),
        ("pending_restart", "ok"),
        ("memory", "warning"),
        ("processor", "critical"),
    ]
    assert result.complete and not result.offline
    html = report.render(result, i18n.load("es"), "es", Identity())
    assert "90 % en uso (1 GB libres de 16 GB)" in html and "Mecánico (HDD)" in html


def test_cancel_does_not_wait_for_the_processor():
    steps = [step for step in performance.STEPS if step.name == "processor"]
    session, start = scan.ScanSession("slow_pc", steps), time.monotonic()
    time.sleep(0.2)
    session.cancel()
    assert time.monotonic() - start < 2 and not session.result.complete


def test_the_estimate_counts_the_processor():
    assert 10 <= scan.estimate_seconds("slow_pc") <= 15


def test_this_pc_answers(monkeypatch):
    monkeypatch.setattr(performance, "SECONDS", 0.3)
    for run in (performance.check_memory, performance.check_processor):
        assert 0 <= run(Context()).values["n"] <= 100
