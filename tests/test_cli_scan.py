import re
import time

import pytest
from typer.testing import CliRunner

from cruzdiag import cli, i18n, network, scan, settings
from cruzdiag.model import Check, Step


def step(name, status="ok", data="connected", after=None, **values):
    return Step(name, lambda context: Check(name, data, status, values), 1, 5, True, after)


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "settings.json"
    folder = str(tmp_path / "reports")
    settings.save(settings.Settings("en", "dark", False, folder), path)
    return path


def run(path, monkeypatch, steps, *options):
    monkeypatch.setitem(scan.PLANS, "no_internet", steps)
    return CliRunner().invoke(cli.build(path), ["scan", *options])


def test_results_and_summary_are_shown_once(path, tmp_path, monkeypatch):
    steps = (
        step("local_ip", data="assigned"),
        step("dns", "critical", "names_found", n=0, total=3),
        step("web"),
    )
    answer = run(path, monkeypatch, steps)
    assert answer.exit_code == 0, answer.output
    lines = [re.sub(r"\s{2,}", "|", line.strip()) for line in answer.output.splitlines()]
    assert lines.count("Local IP address|OK|Assigned [hidden]") == 1
    assert lines.count("DNS|Critical|0 of 3 test names found") == 1
    assert lines.count("Web browsing|Not tested|An earlier check did not pass") == 1
    assert "1 item to review." in lines
    assert not (tmp_path / "reports").exists()


def test_a_corrected_result_replaces_the_first_one(path, monkeypatch):
    steps = (
        step("router", "warning", "replies", n=0, total=4),
        step("internet_ip", after=network.settle_router),
    )
    answer = run(path, monkeypatch, steps)
    assert "Does not answer the test, but internet works" in answer.output
    assert "0 of 4" not in answer.output and "No problems found." in answer.output


def test_save_writes_the_report_in_the_chosen_folder(path, tmp_path, monkeypatch):
    settings.save(settings.Settings("es", "dark", False, str(tmp_path / "reports")), path)
    answer = run(path, monkeypatch, (step("adapter"),), "--save")
    (saved,) = (tmp_path / "reports").iterdir()
    assert answer.exit_code == 0 and str(saved) in answer.output
    assert i18n.load("es")["check.adapter"] in saved.read_text("utf-8")


def test_unavailable_folder_keeps_the_results_on_screen(path, tmp_path, monkeypatch):
    (tmp_path / "reports").write_text("a file, not a folder")
    answer = run(path, monkeypatch, (step("adapter"),), "--save")
    assert answer.exit_code == 1
    assert "Network adapter" in answer.output and "could not be saved" in answer.output


def test_ctrl_c_stops_the_scan_and_shows_what_is_done(path, tmp_path, monkeypatch):
    def slow(context):
        context.cancel.wait(5)

    def pressed(seconds):
        end = time.monotonic() + 0.3
        while time.monotonic() < end:
            pass
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", pressed)
    steps = (step("adapter"), Step("router", slow, 1, 5))
    answer = run(path, monkeypatch, steps, "--save")
    assert answer.exit_code == 1 and "Network adapter" in answer.output
    assert "The scan is not complete. 1 of 2 checks were completed." in answer.output
    (saved,) = (tmp_path / "reports").iterdir()
    assert "1 of 2 checks were completed." in saved.read_text("utf-8")


def test_an_internal_error_is_skipped_and_its_code_shown(path, tmp_path, monkeypatch):
    def broken(context):
        raise ValueError("bug")

    answer = run(path, monkeypatch, (Step("adapter", broken, 1, 5), step("web")))
    (crash_file,) = (tmp_path / "crashes").iterdir()
    assert answer.exit_code == 0 and "Skipped" in answer.output
    assert "Could not be checked: 1." in answer.output
    assert crash_file.stem.removeprefix("crash-") in answer.output


def test_an_error_that_stops_the_scan_says_so(path, monkeypatch):
    def broken(checks):
        raise ValueError("bug")

    answer = run(path, monkeypatch, (step("adapter", after=broken), step("web")))
    assert answer.exit_code == 1
    assert "The scan is not complete. 1 of 2" in answer.output
    assert i18n.load("en")["failure.title_scan"] in answer.output


def test_only_the_real_symptom_is_offered(path):
    assert cli.SYMPTOM not in scan.SAMPLES
    assert CliRunner().invoke(cli.build(path), ["scan", "slow_pc"]).exit_code == 2
