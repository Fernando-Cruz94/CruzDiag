"""Antivirus, firewall, BitLocker, TPM, Secure Boot and BIOS. Every answer is invented.

Only the last test reads this PC.
"""

import json
import re

import psutil
import pytest

from cruzdiag import cause, firmware, i18n, report, scan, security, tech, windows
from cruzdiag.identity import Identity
from cruzdiag.model import Context, Skipped

ON, OFF, PAUSED, EXPIRED = 0x61000, 0x60000, 0x62000, 0x63000
OTHER = "{11111111-2222-3333-4444-555555555555}"
SECRET = "Secret-4301"


@pytest.fixture
def windows_says(monkeypatch):
    def say(raw):
        monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))

    return say


@pytest.fixture
def service(monkeypatch):
    def is_now(state):
        def ask(name):
            if isinstance(state, Exception):
                raise state
            return name, state, "automatic"

        monkeypatch.setattr(security.services, "ask", ask)

    is_now("running")
    return is_now


def shown(check):
    """The result, once its text has been filled in the two languages."""
    for language in i18n.LANGUAGES:
        text = i18n.load(language, technician=True)[f"data.{check.data}"].format(**check.values)
        assert "{" not in text
        numbers = {int(number) for number in re.findall(r"\d+", text)}
        assert numbers >= set(check.values.values())
    return check.data, check.status


# Antivirus


def product(state, who=OTHER):
    return {"Id": who, "State": state}


def defender(on=True, live=True, days=0):
    return {"On": on, "Live": live, "Days": days}


@pytest.mark.parametrize(
    ("products", "details", "expected"),
    [
        ([product(ON, security.DEFENDER)], defender(), ("defender_days", "ok")),
        ([], defender(days=7), ("defender_days", "ok")),
        ([], defender(days=8), ("defender_days", "warning")),
        ([], defender(days=65535), ("antivirus_outdated", "warning")),
        # Its own details win over what Security Center says about it.
        (
            [product(ON, security.DEFENDER.lower())],
            defender(live=False),
            ("antivirus_paused", "warning"),
        ),
        ([product(ON, security.DEFENDER)], defender(on=False), ("antivirus_none", "warning")),
        # With another one, it is normal that Defender is off.
        (
            [product(ON), product(OFF, security.DEFENDER)],
            defender(False),
            ("antivirus_active", "ok"),
        ),
        ([product(ON)], None, ("antivirus_active", "ok")),
        ([product(ON | 0x10)], None, ("antivirus_outdated", "warning")),
        ([product(ON | 0x10), product(ON)], None, ("antivirus_active", "ok")),
        ([product(OFF), product(PAUSED), product(EXPIRED)], None, ("antivirus_none", "warning")),
        ([product(EXPIRED)], defender(on=False), ("antivirus_none", "warning")),
        ([], None, ("antivirus_none", "warning")),
        (None, defender(), ("defender_days", "ok")),  # Windows Server.
    ],
)
def test_antivirus(windows_says, products, details, expected):
    windows_says({"products": products, "defender": details})
    assert shown(security.check_antivirus(Context())) == expected


# Firewall


def firewall(*profiles, others=()):
    rows = [{"On": on} for on in profiles] or None
    return {"profiles": rows, "products": [{"State": state} for state in others]}


@pytest.mark.parametrize(
    ("raw", "state", "expected"),
    [
        (firewall(1, 1, 1), "running", ("firewall_on", "ok")),
        (firewall(1, 1, 0), "running", ("firewall_off", "warning")),
        (firewall(0, 0, 0), "running", ("firewall_off", "warning")),
        (firewall(0, 0, 0, others=[ON]), "running", ("firewall_other", "ok")),
        (firewall(0, 0, 0, others=[OFF]), "running", ("firewall_off", "warning")),
        (firewall(1, 1, 1), "stopped", ("firewall_stopped", "warning")),
        (firewall(), "stopped", ("firewall_stopped", "warning")),
        (firewall(), psutil.NoSuchProcess(0), ("firewall_stopped", "warning")),
        (firewall(others=[ON]), "stopped", ("firewall_other", "ok")),
    ],
)
def test_firewall(windows_says, service, raw, state, expected):
    windows_says(raw)
    service(state)
    assert shown(security.check_firewall(Context())) == expected


@pytest.mark.parametrize(
    ("raw", "state"),
    [(firewall(), "running"), (firewall(1, 1, 1), psutil.AccessDenied()), (firewall(1), "running")],
)
def test_a_firewall_that_cannot_be_read_is_skipped(windows_says, service, raw, state):
    windows_says(raw)
    service(state)
    with pytest.raises(Skipped, match="windows_no_answer"):
        security.check_firewall(Context())


# BitLocker


@pytest.mark.parametrize(
    ("codes", "status", "values"),
    [
        ([2], "ok", (0, 1, 0, 0)),
        ([1, 3, 6], "ok", (3, 0, 0, 0)),
        ([4, 7, 8, None], "ok", (0, 3, 0, 1)),
        ([1, 5, 99], "warning", (1, 0, 1, 1)),
    ],
)
def test_bitlocker(windows_says, codes, status, values):
    windows_says({"drives": [{"Code": code} for code in codes]})
    check = security.check_bitlocker(Context())
    assert shown(check) == ("bitlocker_drives", status)
    assert tuple(check.values[key] for key in ("on", "off", "paused", "unknown")) == values


# TPM and Secure Boot


def chip(code=0, text=r"TPM Trusted Platform Module 2.0 ACPI\MSFT0101\1"):
    return {"Code": code, "Text": text}


OLD_CHIP = chip(0, r"TPM Trusted Platform Module 1.2 ACPI\IFX0102\1")
NOT_A_TPM = chip(10, r"amdpsp AMD PSP 10.0 Device PCI\VEN_1022&DEV_15C7")


@pytest.mark.parametrize(
    ("chips", "secure", "data", "status", "values"),
    [
        ([chip()], 1, "tpm_secure", "ok", {"major": 2, "minor": 0}),
        ([OLD_CHIP, NOT_A_TPM], 0, "tpm_open", "ok", {"major": 1, "minor": 2}),
        ([], None, "no_tpm_open", "ok", {}),
        ([NOT_A_TPM, chip(22)], 1, "no_tpm_secure", "ok", {}),
        ([chip(10)], 1, "tpm_error_secure", "warning", {"code": 10}),
        # Without a driver there is no service, only the model.
        ([chip(28, r" ACPI\MSFT0101\1")], 0, "tpm_error_open", "warning", {"code": 28}),
        ([chip(10), chip()], 1, "tpm_secure", "ok", {"major": 2, "minor": 0}),
    ],
)
def test_tpm_and_secure_boot(monkeypatch, windows_says, chips, secure, data, status, values):
    windows_says({"chips": chips})
    state = {} if secure is None else {"UEFISecureBootEnabled": secure}
    monkeypatch.setattr(windows, "values", lambda root, path: state)
    check = firmware.check_tpm(Context())
    assert shown(check) == (data, status) and check.values == values


# BIOS


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("04/29/2025", {"year": 2025, "month": 4, "day": 29}),
        ("12/31/99", {"year": 1999, "month": 12, "day": 31}),
        ("31/12/2020", {}),
        ("", {}),
        (None, {}),
    ],
)
def test_bios(monkeypatch, day, expected):
    raw = {"BIOSVendor": "Maker ", "BIOSVersion": SECRET, "BIOSReleaseDate": day}
    monkeypatch.setattr(windows, "values", lambda root, path: raw)
    context = Context()
    check = firmware.check_bios(context)
    assert shown(check) == ("bios_date" if expected else "bios_no_date", "ok")
    assert check.values == expected
    assert firmware.bios(context.facts) == [("Maker", SECRET)]


@pytest.mark.parametrize("language", ["en", "es"])
def test_the_bios_date_always_has_two_figures(language):
    text = i18n.load(language, technician=True)["data.bios_date"]
    assert text.format(year=2025, month=4, day=9).endswith(" 2025-04-09")


def test_a_pc_without_bios_data_is_skipped(monkeypatch):
    monkeypatch.setattr(windows, "values", lambda root, path: {})
    context = Context()
    with pytest.raises(Skipped, match="windows_no_answer"):
        firmware.check_bios(context)
    assert firmware.bios(context.facts) == []


# All of them


@pytest.mark.parametrize(
    ("run", "wrong"),
    [
        (security.check_antivirus, {"products": None, "defender": None}),
        (security.check_antivirus, {"products": [product("1")], "defender": None}),
        (security.check_antivirus, {"products": [], "defender": defender(on=None)}),
        (security.check_antivirus, {"products": [], "defender": defender(days=None)}),
        (security.check_antivirus, {}),
        (security.check_firewall, firewall(1, 1, "0")),
        (security.check_firewall, {"profiles": None, "products": None}),
        (security.check_bitlocker, {"drives": []}),
        (security.check_bitlocker, {"drives": [{"Code": None}]}),
        (security.check_bitlocker, {"drives": [{"Code": "1"}]}),
        (firmware.check_tpm, {"chips": [chip("0")]}),
        (firmware.check_tpm, {"chips": [chip(0, None)]}),
    ],
)
def test_an_answer_that_cannot_be_read_is_skipped(windows_says, service, run, wrong):
    windows_says(wrong)
    with pytest.raises(Skipped, match="windows_no_answer"):
        run(Context())


@pytest.mark.parametrize(
    "query", (security.ANTIVIRUS, security.FIREWALL, security.BITLOCKER, firmware.QUERY)
)
def test_the_queries_only_read(query):
    assert set(re.findall(r"\b[A-Z][a-z]+-[A-Z]\w+", query)) <= {
        "Get-CimInstance",
        "Get-NetFirewallProfile",
        "New-Object",
        "Select-Object",
        "ForEach-Object",
        "ConvertTo-Json",
    }
    # The only object of Windows that is made is the one that reads the drives.
    assert query.count("New-Object") == query.count("Shell.Application")


def test_each_problem_has_its_cause_and_the_bios_has_none(windows_says, monkeypatch, service):
    windows_says(
        {"products": [], "defender": None, "profiles": [{"On": 0}] * 3}
        | {"drives": [{"Code": 5}], "chips": [chip(10)]}
    )
    session = scan.ScanSession("full", (*security.STEPS, *firmware.STEPS))
    session.wait()
    found = [(c.key, c.status) for c in cause.causes(session.result)]
    assert found == [(name, "warning") for name in ("antivirus", "firewall", "bitlocker", "tpm")]


def test_the_bios_version_is_on_screen_and_never_in_the_report(tmp_path, monkeypatch):
    raw = {"BIOSVendor": "Maker", "BIOSVersion": SECRET, "BIOSReleaseDate": "04/29/2025"}
    monkeypatch.setattr(windows, "values", lambda root, path: raw)
    monkeypatch.setattr(tech, "FULL", ())
    monkeypatch.setattr(tech, "ADVANCED", firmware.STEPS[1:])
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    api.set_level("advanced")
    api.start_checks("full", [])
    api._session.wait()
    assert api.explain()["bios"] == [("Maker", SECRET)]
    hidden = json.dumps(api.progress()) + json.dumps(api._session.result.to_dict())
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        hidden += report.render(api._session.result, texts, language, Identity(), "Full")
    assert "bios_date" in hidden and SECRET not in hidden


def test_this_pc_answers():
    """The clean Windows of GitHub may not have all the data, but nothing can fail inside."""
    session = scan.ScanSession("full", (*security.STEPS, *firmware.STEPS))
    session.wait(130)
    assert session.result.complete and not session.result.problems
    for check in session.result.checks:
        assert check.status != "skipped" or check.data in ("windows_no_answer", "too_long")
        shown(check)
