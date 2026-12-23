import re
import time
from pathlib import Path

import pytest

from cruzdiag import i18n, report, scan
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Skipped, Step

WHO = Identity("TEST-PC", "test-user", "Maker Laptop 5")


def step(name, status="ok", data="connected", layer=True, **options):
    return Step(name, lambda context: Check(name, data, status), 1, 5, layer, **options)


OFFLINE = (step("adapter"), step("dns", "critical"), step("web"))


def finished(steps=OFFLINE, symptom="no_internet"):
    session = scan.ScanSession(symptom, steps)
    session.wait()
    return session


def statuses(session):
    return [check.status for check in session.result.checks]


def test_layers_after_the_failure_are_not_tested():
    session = finished()
    assert statuses(session) == ["ok", "critical", "not_tested"]
    assert session.result.complete and session.result.offline
    assert session.result.to_dict()["to_review"] == 1


def test_independent_checks_continue_after_a_failure():
    steps = (step("disk", "critical", layer=False), step("audio", layer=False))
    session = finished(steps, "slow_pc")
    assert statuses(session) == ["critical", "ok"]
    assert not session.result.offline


def test_a_broken_check_is_skipped_and_the_scan_continues():
    def broken(context):
        raise ValueError("bug")

    def no_data(context):
        raise Skipped("windows_no_answer")

    session = finished((Step("adapter", broken, 1, 5), Step("router", no_data, 1, 5), step("web")))
    assert statuses(session) == ["skipped", "skipped", "ok"]
    assert [c.data for c in session.result.checks][:2] == ["check_failed", "windows_no_answer"]
    assert session.result.complete and session.result.to_dict()["skipped"] == 2


def test_a_check_that_takes_too_long_is_skipped():
    slow = Step("adapter", lambda context: context.cancel.wait(5), 1, limit=0.1)
    session = finished((slow, step("web")))
    assert statuses(session) == ["skipped", "ok"]
    assert session.result.checks[0].data == "too_long"


def test_cancel_stops_soon_and_leaves_an_incomplete_result():
    slow = Step("adapter", lambda context: time.sleep(3), 1, limit=30)
    session, start = scan.ScanSession("no_internet", (slow,)), time.monotonic()
    session.cancel()
    assert time.monotonic() - start < 1
    assert not session.progress()["running"]
    assert not session.result.complete


def test_real_and_sample_symptoms():
    assert not finished().result.sample
    assert all(finished(OFFLINE, symptom).result.sample for symptom in scan.SAMPLES)
    assert set(scan.PLANS) == {"no_internet", "slow_pc", "low_disk", "apps_closing", *scan.SAMPLES}


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_client_report_has_results_and_no_diagnosis(language):
    texts, result = i18n.load(language), finished().result
    result.checks[0] = Check("router", "replies", "warning", {"n": 2, "total": 4})
    html = report.render(result, texts, language, WHO)
    for check in result.checks:
        assert texts[f"check.{check.name}"] in html
        assert texts[f"data.{check.data}"].format(**check.values) in html
    assert texts["app.sample"] not in html
    assert not re.search(r"root cause|causa raíz|how to fix|cómo arreglar|ipconfig", html, re.I)


def test_sample_report_says_so():
    texts = i18n.load("en")
    assert texts["app.sample"] in report.render(
        finished(OFFLINE, "no_audio").result, texts, "en", WHO
    )


def test_saving_twice_never_overwrites(tmp_path):
    result = finished().result
    first = report.save("one", result, tmp_path, WHO)
    second = report.save("two", result, tmp_path, WHO)
    assert first != second
    assert first.read_text("utf-8") == "one"
    assert len(list(tmp_path.iterdir())) == 2


def test_a_failed_save_leaves_no_file(tmp_path, monkeypatch):
    def disk_full(self, text, encoding):
        self.write_bytes(b"half")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_text", disk_full)
    with pytest.raises(OSError):
        report.save("whole report", finished().result, tmp_path, WHO)
    assert list(tmp_path.iterdir()) == []


def test_a_report_that_cannot_be_saved_is_logged(tmp_path, caplog):
    folder = tmp_path / "private"
    folder.write_text("a file, not a folder")
    with pytest.raises(OSError):
        report.save("", scan.ScanResult("slow_pc", 0), folder, WHO)
    (line,) = caplog.messages
    assert line == "report.html not written: FileExistsError 17"
