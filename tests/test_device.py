"""Windows is simulated, except in the last tests, which read this PC."""

import json
import re
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from cruzdiag import cli, device, disk, i18n, identity, settings, windows
from cruzdiag.model import Context, Skipped

GB = 1024**3
RAW = {
    "complete": True,
    "system": [{"Caption": "Microsoft Windows 11 Pro", "BuildNumber": "1", "OSArchitecture": "x"}],
    "computer": [{"Manufacturer": "Maker", "Model": "Laptop 5", "SystemFamily": "Family"}],
    "board": [{"Manufacturer": "Boards Inc.", "Product": "B-1"}],
    "processors": [{"Name": "CPU  X", "NumberOfCores": 4, "NumberOfLogicalProcessors": 8}],
    "adapters": [
        {
            "InterfaceDescription": "Radio [5 GHz]",
            "InterfaceType": 71,
            "MediaConnectState": 1,
            "InterfaceAdminStatus": 1,
        }
    ],
}
PERSONAL = {
    "complete": True,
    "bios": [{"SerialNumber": "SERIAL-1"}],
    "networks": [
        {"IPAddress": ["192.0.2.9"], "MACAddress": "00-VIRTUAL", "DefaultIPGateway": None},
        {
            "IPAddress": ["192.0.2.7", "2001:db8::7"],
            "MACAddress": "00-REAL",
            "DefaultIPGateway": ["192.0.2.1"],
        },
    ],
}
DISKS = {
    "drives": [{"DeviceID": "C:", "Size": 500 * GB, "FreeSpace": 4 * GB}],
    "partitions": [],
    "disks": [],
    "physical": [],
}
SECRETS = ("SERIAL-1", "192.0.2.7", "00-REAL")


@pytest.fixture
def pc(monkeypatch):
    """A simulated PC. Change ``raw`` before reading; ``asked`` keeps the questions."""
    fake = SimpleNamespace(raw=json.loads(json.dumps(RAW)), asked=[])

    def run(context, command, timeout):
        question = command[-1].removeprefix(windows.ONLY_WINDOWS)
        fake.asked.append(question)
        answers = {device.QUERY: fake.raw, device.PERSONAL_QUERY: PERSONAL, disk.QUERY: DISKS}
        return json.dumps(answers[question])

    monkeypatch.setattr(Context, "run", run)
    monkeypatch.setenv("SYSTEMDRIVE", "C:")
    monkeypatch.setattr(identity, "user_name", lambda: "test-user")
    monkeypatch.setattr(identity, "pc_name", lambda: "TEST-PC")
    monkeypatch.setattr(device, "resolutions", lambda: [(1920, 1080)])
    monkeypatch.setattr(device.psutil, "sensors_battery", lambda: None)
    return fake


def fact(name, sheet=None):
    (found,) = [f for f in (sheet or device.read()).facts if f.name == name]
    return found


def test_personal_data_is_hidden_and_not_even_asked(pc):
    sheet = device.read()
    assert [f.data for f in sheet.facts[-3:]] == ["device.hidden"] * 3
    assert [f.values["name"] for f in sheet.facts[:2]] == ["TEST-PC", "test-user"]
    assert not any(secret in str(sheet) for secret in SECRETS)
    assert device.PERSONAL_QUERY not in pc.asked and len(pc.asked) == 2


def test_personal_data_is_shown_when_asked(pc):
    sheet = device.read(personal=True)
    shown = [f.values["name"] for f in sheet.facts[-3:]]
    assert shown == ["192.0.2.7", "00-REAL", "SERIAL-1"]
    assert "00-VIRTUAL" not in str(sheet)


@pytest.mark.parametrize(
    ("maker", "model", "family", "data", "name"),
    [
        ("Dell Inc.", "XPS 13", "XPS", "is", "Dell Inc. XPS 13"),
        ("HP", "HP ProBook 450", "", "is", "HP ProBook 450"),
        ("LENOVO", "20XW", "ThinkPad X1", "is", "LENOVO 20XW (ThinkPad X1)"),
        ("ASUS", "System Product Name", "", "board", "Boards Inc. B-1"),
        ("", "To be filled by O.E.M.", None, "board", "Boards Inc. B-1"),
    ],
)
def test_maker_and_model(pc, maker, model, family, data, name):
    pc.raw["computer"] = [{"Manufacturer": maker, "Model": model, "SystemFamily": family}]
    found = fact("device.computer")
    assert (found.data, found.values["name"]) == (f"device.{data}", name)


def test_a_pc_without_any_model(pc):
    pc.raw["computer"][0]["Model"], pc.raw["board"] = "Default string", []
    assert fact("device.computer").data == "device.no_model"


def test_several_processors_are_added_up(pc):
    pc.raw["processors"] *= 2
    assert fact("check.processor").values == {"name": "CPU X", "cores": 8, "threads": 16}


def test_adapters_say_their_state_and_the_connected_go_first(pc):
    def adapter(name, kind, connected, enabled):
        keys = ("InterfaceDescription", "InterfaceType", "MediaConnectState")
        values = dict(zip(keys, (name, kind, connected), strict=True))
        return values | {"InterfaceAdminStatus": enabled}

    pc.raw["adapters"] = [adapter("a", 71, 2, 1), adapter("b", 6, 1, 1), adapter("c", 243, 2, 2)]
    found = [f for f in device.read().facts if f.name in ("device.wifi", "device.cable")]
    assert [f.data for f in found] == ["device.connected", "device.disconnected"]
    assert fact("device.network").data == "device.disabled"
    pc.raw["adapters"] = []
    assert fact("device.network").data == "data.no_adapter"


def test_high_use_has_its_status(pc):
    assert fact("check.windows_disk").status == "critical"
    # The type is unknown here, and it says so.
    assert (fact("check.disk_type").data, fact("check.disk_type").status) == (
        "data.type_unknown",
        "skipped",
    )


@pytest.mark.parametrize(("plugged", "data"), [(True, "plugged"), (False, "on_battery")])
def test_battery(pc, monkeypatch, plugged, data):
    assert fact("device.battery").data == "device.not_present"
    battery = SimpleNamespace(percent=79.6, power_plugged=plugged)
    monkeypatch.setattr(device.psutil, "sensors_battery", lambda: battery)
    found = fact("device.battery")
    assert (found.data, found.values) == (f"device.{data}", {"n": 79})


def test_time_since_the_last_restart(pc, monkeypatch):
    monkeypatch.setattr(device.time, "time", lambda: 1_000_000.0)
    monkeypatch.setattr(device.psutil, "boot_time", lambda: 1_000_000.0 - 3600 * 50 - 10)
    values = fact("device.restart").values
    assert (values["days"], values["hours"]) == (2, 2)


def test_windows_without_data_leaves_the_rest(pc, monkeypatch):
    def run(context, command, timeout):
        raise Skipped("windows_no_answer")

    monkeypatch.setattr(Context, "run", run)
    sheet = device.read()
    assert fact("device.system", sheet).status == "skipped"
    assert fact("device.screen", sheet).values == {"width": 1920, "height": 1080}
    assert sheet.problems == []


def test_an_error_of_windows_is_not_shown_as_missing_hardware(monkeypatch):
    """The real PowerShell is asked for classes that do not exist."""
    for name in ("QUERY", "PERSONAL_QUERY"):
        query = getattr(device, name).replace("Win32_", "NoSuch_").replace("MSFT_", "NoSuch_")
        monkeypatch.setattr(device, name, query)
    sheet = device.read(personal=True)
    assert sheet.problems == []
    names = ("system", "computer", "network", "ip", "mac", "serial")
    for found in (fact(f"device.{name}", sheet) for name in names):
        assert (found.data, found.status) == ("data.windows_no_answer", "skipped")


def terminal(tmp_path, *options, language="en"):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(language), path)
    return CliRunner().invoke(cli.build(path), ["device", *options])


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_terminal(pc, tmp_path, monkeypatch, language):
    monkeypatch.setenv("COLUMNS", "200")
    texts = i18n.load(language, technician=True)
    answer = terminal(tmp_path, language=language)
    assert answer.exit_code == 0, answer.output
    assert "Radio [5 GHz]" in answer.output and texts["status.critical"] in answer.output
    assert answer.output.count(texts["device.hidden"]) == 3
    assert texts["device.personal_hidden"] in answer.output
    assert not any(secret in answer.output for secret in SECRETS)
    answer = terminal(tmp_path, "--show-personal", language=language)
    assert all(secret in answer.output for secret in SECRETS)
    assert texts["device.personal_shown"] in answer.output


def test_an_error_of_cruzdiag_hides_nothing_else(pc, tmp_path, monkeypatch):
    def broken():
        raise ValueError("bug")

    monkeypatch.setattr(device, "resolutions", broken)
    monkeypatch.setattr(device.psutil, "boot_time", broken)
    answer = terminal(tmp_path)
    assert answer.exit_code == 0 and "Laptop 5" in answer.output
    # Two different parts, two different codes.
    assert len(list((tmp_path / "crashes").iterdir())) == 2
    assert "Where: Screen" in answer.output and "Where: Last restart" in answer.output


@pytest.mark.parametrize("query", [device.QUERY, device.PERSONAL_QUERY])
def test_the_queries_only_read(query):
    verbs = set(re.findall(r"\b[A-Z][a-z]+-[A-Z]\w+", query))
    allowed = {"Get-CimInstance", "Select-Object", "Where-Object"}
    assert verbs <= allowed | {"ConvertTo-Json", "ForEach-Object"}


def test_letters_of_any_language_arrive_well():
    query = "@{ name = 'Port' + [char]0xE1 + 'til ' + [char]0x2122 }" + windows.TO_JSON
    assert windows.read(Context(), "test", query, dict) == {"name": "Portátil ™"}


def test_this_pc_answers():
    sheet = device.read()
    assert sheet.problems == [] and fact("device.system", sheet).status == ""
    texts = i18n.load("en", technician=True)
    for found in sheet.facts:
        assert texts[found.name] and texts[found.data].format(**found.values)
