import re
import time
from dataclasses import replace

import pytest
from typer.testing import CliRunner

from cruzdiag import cli, cli_screen, i18n, network, scan, settings, tech
from cruzdiag.model import LEVELS, Check, Step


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

    monkeypatch.setattr(cli_screen.time, "sleep", pressed)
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


def test_the_terminal_offers_what_the_window_does(path):
    offered = {symptom.replace("-", "_") for symptom in cli.Symptom}
    assert offered == {*tech.SYMPTOMS, "full"} == {"full", *scan.PLANS} - {"not_sure"}
    assert CliRunner().invoke(cli.build(path), ["scan", "not-sure"]).exit_code == 2


class FakeUsage:
    """Programs with invented names."""

    def top(self):
        return [("[browser].exe", 3.21)], []


def scan_pc(path, monkeypatch, name, steps, *options):
    monkeypatch.setattr(cli.processes, "Usage", FakeUsage)
    monkeypatch.setattr(cli_screen.startup, "programs", lambda facts: ["[music] player"])
    monkeypatch.setitem(scan.PLANS, name.replace("-", "_"), steps)
    return CliRunner().invoke(cli.build(path), ["scan", name, *options])


def test_slow_pc_shows_one_main_problem_and_the_programs(path, tmp_path, monkeypatch):
    steps = (
        step("disk_type", data="mechanical_disk"),
        step("memory", "critical", "memory_use", n=96, free=0, size=8),
        step("processor", "warning", "cpu_use", n=90, seconds=10),
    )
    # In the PC a failure does not stop the next checks.
    steps = tuple(replace(item, layer=False) for item in steps)
    answer = scan_pc(path, monkeypatch, "slow-pc", steps, "--save")
    texts = i18n.load("en", technician=True)
    assert answer.exit_code == 0, answer.output
    assert answer.output.count(texts["root.main"]) == 1
    assert texts["root.title"] not in answer.output and "consequence" not in answer.output
    assert texts["memory.title"] in answer.output
    assert texts["root.others"] in answer.output and texts["processor.title"] in answer.output
    assert texts["root.mechanical"] in answer.output
    assert "3.2 GB   [browser].exe" in answer.output and texts["tech.top_none"] in answer.output
    assert "[music] player" in answer.output
    (saved,) = (tmp_path / "reports").iterdir()
    html = saved.read_text("utf-8")
    assert "browser" not in html and "music" not in html


def test_low_disk_without_problems_and_without_programs(path, monkeypatch):
    values = {"drive": "C", "free": 200, "size": 500, "n": 40}
    steps = (step("windows_disk", data="drive_free", **values),)
    answer = scan_pc(path, monkeypatch, "low-disk", steps)
    texts = i18n.load("en", technician=True)
    assert "C: 200 GB free of 500 GB (40%)" in answer.output
    assert texts["root.none_low_disk"] in answer.output
    assert "browser" not in answer.output and "music" not in answer.output
    assert texts["root.main"] not in answer.output


@pytest.mark.parametrize("level", LEVELS)
def test_the_full_scan_does_the_same_checks_as_the_window(path, tmp_path, monkeypatch, level):
    real, asked = scan.ScanSession, []

    def session(symptom, steps, *others):
        asked.append((symptom, [step.name for step in steps]))
        return real(symptom, (), *others)

    monkeypatch.setattr(scan, "ScanSession", session)
    answer = CliRunner().invoke(cli.build(path), ["scan", "full", "--level", level])
    assert answer.exit_code == 0, answer.output
    window = tech.TechApi(path, tmp_path)
    window.set_level(level)
    (row,) = (row for row in window.home()["symptoms"] if row["name"] == "full")
    assert asked == [("full", row["steps"])]
    total = i18n.load("en", technician=True)["scan.total"]
    time = f"{row['seconds']} s"
    assert total.format(n=len(row["steps"]), time=time) in answer.output


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_full_scan_saves_only_the_names_that_help(path, tmp_path, monkeypatch, language):
    def bios(context):
        context.facts["bios"] = {"version": [("[Maker]", "F.42")]}
        return Check("bios", "bios_no_date", "ok")

    settings.save(settings.Settings(language, "dark", False, str(tmp_path / "reports")), path)
    memory = Step(
        "memory",
        lambda c: Check("memory", "memory_use", "critical", dict(n=96, free=0, size=8)),
        1,
        5,
    )
    monkeypatch.setattr(cli.processes, "Usage", FakeUsage)
    monkeypatch.setattr(cli_screen.startup, "programs", lambda facts: ["[music] player"])
    monkeypatch.setattr(tech, "ADVANCED", (Step("bios", bios, 1, 5),))
    monkeypatch.setattr(tech, "FULL", (memory,))
    options = ["scan", "full", "--save", "--level", "advanced"]
    answer = CliRunner().invoke(cli.build(path), options)
    texts = i18n.load(language, technician=True)
    assert answer.exit_code == 0, answer.output
    assert answer.output.startswith(texts["home.full_name"])
    assert texts["memory.title"] in answer.output
    names = ("[browser].exe", "[music] player", "F.42", "[Maker]")
    assert all(name in answer.output for name in names)
    (saved,) = (tmp_path / "reports").iterdir()
    html = saved.read_text("utf-8")
    assert f"<h1>{texts['home.full_name']}" in html
    assert [name in html for name in names] == [False, False, True, True]


def test_the_full_scan_opens_the_sites_of_the_technician(path, monkeypatch):
    current, _ = settings.load(path)
    current.test_sites = ["https://a.test"]
    settings.save(current, path)
    monkeypatch.setattr(cli.processes, "Usage", FakeUsage)
    monkeypatch.setattr(tech, "FULL", (step("web"),))
    monkeypatch.setattr(
        cli.explain.compare, "open_sites", lambda sites: dict.fromkeys(sites, "open")
    )
    answer = CliRunner().invoke(cli.build(path), ["scan", "full"])
    assert answer.exit_code == 0 and "https://a.test" in answer.output
    assert "Estimated time: 2 s" in answer.output
