import json
import re
from importlib.resources import files
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cruzdiag import cause, cli, i18n, network, scan, settings
from cruzdiag.model import Check, Step

GOOD = {
    "adapter": ("wifi_connected", "ok"),
    "local_ip": ("assigned", "ok"),
    "router": ("replies", "ok"),
    "internet_ip": ("replies", "ok"),
    "dns": ("names_found", "ok"),
    "web": ("pages_opened", "ok"),
}


def result(total=6, **changes):
    """A finished scan, with the layers after a failure not tested, as the engine leaves them."""
    checks, blocked = [], False
    for name, good in (GOOD | changes).items():
        data, status, *count = ("earlier_failed", "not_tested") if blocked else good
        values = {"n": count[0] if count else 1, "total": 4} if data in cause.COUNTED else {}
        checks.append(Check(name, data, status, values))
        blocked = blocked or (status == "critical" and name != "router")
    return scan.ScanResult("no_internet", total, checks)


@pytest.mark.parametrize(
    ("name", "data", "status", "key"),
    [
        ("adapter", "no_adapter", "critical", "no_adapter"),
        ("adapter", "adapter_disabled", "critical", "adapter_disabled"),
        ("adapter", "not_connected", "critical", "not_connected"),
        ("local_ip", "automatic_address", "critical", "automatic_address"),
        ("local_ip", "no_address", "critical", "no_address"),
        ("router", "no_router", "critical", "no_router"),
        ("router", "replies", "warning", "router_warning"),
        ("internet_ip", "replies", "critical", "internet_ip_critical"),
        ("internet_ip", "replies", "warning", "internet_ip_warning"),
        ("dns", "names_found", "critical", "dns_critical"),
        ("dns", "names_found", "warning", "dns_warning"),
        ("web", "sign_in", "critical", "sign_in"),
        ("web", "certificate", "warning", "certificate"),
        ("web", "pages_opened", "critical", "web_critical"),
        ("web", "pages_opened", "warning", "web_warning"),
    ],
)
def test_cause_of_each_failure(name, data, status, key):
    found = cause.find(result(**{name: (data, status)}))
    assert (found.key, found.check, found.unsure) == (key, name, False)
    assert found.consequences == ()


def test_silent_router_is_the_cause_and_no_internet_its_consequence():
    silent = ("replies", "critical", 0)
    found = cause.find(result(router=silent, internet_ip=silent))
    assert (found.key, found.consequences) == ("router_critical", ("internet_ip",))


def test_every_failure_of_the_checks_has_a_cause():
    code = Path(network.__file__).read_text("utf-8")
    pattern = r'Check\("(\w+)", "(\w+)", "(critical|warning)"'
    failures = set(re.findall(pattern, code))
    assert len(failures) > 5
    for name, data, status in failures:
        assert cause.find(result(**{name: (data, status)})).key in cause.COMMANDS


def test_a_failure_wins_over_an_earlier_warning():
    found = cause.find(result(router=("replies", "warning", 3), dns=("names_found", "critical", 0)))
    assert found.key == "dns_critical" and not found.unsure


def test_skipped_layer_before_the_cause_is_said():
    skipped = ("windows_no_answer", "skipped")
    assert cause.find(result(router=skipped, dns=("names_found", "critical", 0))).unsure
    assert not cause.find(result(dns=("names_found", "critical", 0), web=skipped)).unsure


def pc(total=4, **statuses):
    """A finished "Slow PC" scan. The checks are independent."""
    names = ("windows_disk", "disk_type", "memory", "processor")
    checks = [Check(name, "connected", statuses.get(name, "ok")) for name in names]
    return scan.ScanResult("slow_pc", total, checks)


def test_the_worst_check_of_the_pc_is_the_main_problem():
    statuses = {"windows_disk": "warning", "memory": "critical", "processor": "critical"}
    found = cause.find(pc(**statuses))
    others = [other.key for other in cause.causes(pc(**statuses))[1:]]
    assert (found.key, others) == ("memory", ["processor", "windows_disk"])
    assert found.consequences == () and not found.unsure


def test_the_pc_without_problems_has_no_main_one():
    assert cause.find(pc(memory="skipped")) is None
    assert cause.find(pc(total=5, memory="warning")) is None  # The scan was stopped.
    assert cause.find(pc(total=5, memory="critical")).key == "memory"


SEVERAL = {"installed", "windows_settings"}  # Each one finds several problems.


def test_every_check_of_the_pc_that_can_fail_has_a_cause():
    names = {step.name for name in ("slow_pc", "low_disk") for step in scan.PLANS[name]}
    assert names - {"disk_type", "startup", "temporary", "space", *SEVERAL} <= cause.COMMANDS.keys()


def test_every_symptom_of_the_terminal_has_its_advice():
    texts = i18n.load("en", technician=True)
    for symptom in cli.Symptom:
        assert f"root.none_{symptom.replace('-', '_')}" in texts


def test_no_cause_is_invented():
    assert cause.find(result()) is None
    assert cause.find(result(web=("too_long", "skipped"))) is None
    # Nothing confirmed that this router is the problem.
    silent = ("replies", "warning", 0)
    assert cause.find(result(router=silent, internet_ip=("too_long", "skipped"))) is None
    # The scan was stopped, so a later check could have corrected this one.
    assert cause.find(result(total=7, router=("replies", "warning", 2))) is None


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_cause_has_its_texts(language):
    texts = i18n.load(language, technician=True)
    for key in cause.COMMANDS:
        for part in ("title", "why", "command"):
            assert texts[f"{key}.{part}"].strip(), key
        steps = texts[f"{key}.steps"].splitlines()
        assert 2 <= len(steps) <= 4 and all(step.strip() for step in steps), key


def test_technician_catalogs_match_and_repeat_nothing():
    en, es = (files("cruzdiag").joinpath("locales", "tech", f"{c}.toml") for c in ("en", "es"))
    assert en.is_file() and es.is_file()
    common = i18n.load("en").keys()
    english, spanish = (i18n.load(code, technician=True) for code in ("en", "es"))
    assert english.keys() == spanish.keys()
    for key in english.keys() - common:
        holes = [set(re.findall(r"{\w+}", texts[key])) for texts in (english, spanish)]
        assert holes[0] == holes[1], key
    sections = {key.split(".")[0] for key in english.keys() - common}
    # The checks and the mode that only the technician has are named like the others.
    assert sections & {key.split(".")[0] for key in common} <= {"check", "doing", "data", "mode"}
    for language in i18n.LANGUAGES:
        own = i18n._read("tech", f"{language}.toml").keys()
        assert not own & i18n.load(language).keys()


def test_client_texts_have_no_cause_and_no_steps():
    for language in i18n.LANGUAGES:
        client, technician = i18n.load(language), i18n.load(language, technician=True)
        assert not {key.split(".")[0] for key in client} & {"root", "tech", *cause.COMMANDS}
        visible = json.dumps(client, ensure_ascii=False)
        assert not any(command in visible for command in cause.COMMANDS.values())
        assert not any(technician[f"{key}.title"] in visible for key in cause.COMMANDS)


def test_commands_are_only_text():
    code = Path(cause.__file__).read_text("utf-8")
    assert not re.search(r"import (os|subprocess|ctypes)|\.run\(|Popen|startfile", code)


def terminal(tmp_path, monkeypatch, found, language="en"):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(language), path)
    steps = tuple(Step(c.name, lambda context, c=c: c, 1, 5) for c in found.checks)
    monkeypatch.setitem(scan.PLANS, "no_internet", steps)
    answer = CliRunner().invoke(cli.build(path), ["scan"])
    assert answer.exit_code == 0, answer.output
    return answer.output


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_terminal_shows_one_cause_with_its_steps(tmp_path, monkeypatch, language):
    silent = ("replies", "critical", 0)
    found = result(router=silent, internet_ip=silent)
    output = terminal(tmp_path, monkeypatch, found, language)
    texts = i18n.load(language, technician=True)
    assert output.count(texts["root.title"]) == 1
    assert output.count(texts["root.consequence"]) == 1
    for number, step in enumerate(texts["router_critical.steps"].splitlines(), 1):
        assert f"{number}. {step}" in output
    assert "    ipconfig /all" in output.splitlines()


def test_terminal_without_problems_says_what_to_try(tmp_path, monkeypatch):
    output = terminal(tmp_path, monkeypatch, result())
    texts = i18n.load("en", technician=True)
    assert texts["root.none_no_internet"] in output and texts["root.title"] not in output
