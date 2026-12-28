"""Installed programs and settings. The registry is invented, except where it says "this PC"."""

import json
import re
import sys
from datetime import date, timedelta

import pytest

from cruzdiag import cause, closings, events, i18n, installed, report, scan, tuning, windows
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Context, Skipped


@pytest.fixture
def registry(monkeypatch):
    """Fill it with ``{(root, path): values}``."""
    data = {}

    def keys(root, path):
        inside = [p[len(path) + 1 :] for r, p in data if r == root and p.startswith(path + "\\")]
        return list(dict.fromkeys(name.split("\\")[0] for name in inside))

    monkeypatch.setattr(windows, "values", lambda root, path: data.get((root, path), {}))
    monkeypatch.setattr(windows, "keys", keys)
    return data


def install(registry, *programs, place=0):
    root, path = installed.PLACES[place]
    for n, (name, days) in enumerate(programs):
        values = {"DisplayName": name}
        if days is not None:
            values["InstallDate"] = f"{date.today() - timedelta(days):%Y%m%d}"
        registry[root, rf"{path}\{place}-{len(registry)}-{n}"] = values


def test_programs_are_read_once_from_the_three_places(registry):
    install(registry, ("Editor", 9), ("Editor", 4), ("No date", None))
    install(registry, ("Editor", None), ("Player", 0), place=2)
    root, path = installed.PLACES[1]
    registry[root, rf"{path}\hidden"] = {"DisplayName": "Part", "SystemComponent": 1}
    registry[root, rf"{path}\unnamed"] = {"DisplayName": 5}
    registry[root, rf"{path}\wrong"] = {"DisplayName": "Wrong date", "InstallDate": "5/4/2026"}
    context = Context()
    expected = [("Editor", 4), ("No date", None), ("Player", 0), ("Wrong date", None)]
    assert installed.programs(context) == expected
    registry.clear()
    assert installed.programs(context) == expected


@pytest.mark.parametrize(
    ("name", "kind"),
    (
        ("McAfee LiveSafe", "antivirus"),
        ("Norton 360", "antivirus"),
        ("AVG AntiVirus Free", "antivirus"),
        ("ESET Security", "antivirus"),
        ("G DATA INTERNET SECURITY", "antivirus"),
        ("Avast Secure Browser", ""),
        ("Norton Ghost", ""),
        ("Kaspersky Safe Kids", ""),
        ("Bitdefender Endpoint Encryption", ""),
        ("Kaspersky Password Manager", ""),
        ("Avast Cleanup Premium", "optimizer"),
        ("Driver Booster 11", "optimizer"),
        ("Dell SupportAssist", "maker"),
        ("Armoury Crate Service", "maker"),
        # Useful programs that only look similar.
        ("AVGo Player", ""),
        ("CCleaner 7", ""),
        ("Intel(R) Management Engine Components", ""),
        ("Microsoft Edge", ""),
        ("Panda3D SDK 1.10", ""),
    ),
)
def test_only_known_programs_are_classified(name, kind):
    assert installed.kind(name) == kind


@pytest.mark.parametrize(
    ("names", "status", "values"),
    (
        (("Editor",), "ok", (0, 0, 0)),
        (("McAfee LiveSafe",), "ok", (1, 0, 0)),
        # Several lines of one maker are one antivirus.
        (("McAfee LiveSafe", "McAfee Total Protection"), "ok", (1, 0, 0)),
        (("McAfee LiveSafe", "Norton 360"), "warning", (2, 0, 0)),
        (("Driver Booster 11", "Dell SupportAssist"), "warning", (0, 1, 1)),
    ),
)
def test_only_what_gets_in_the_way_is_a_warning(registry, registered, names, status, values):
    registered(None)
    install(registry, *((name, 100) for name in names))
    check = installed.check_installed(Context())
    assert check.status == status and tuple(check.values.values()) == values


@pytest.fixture
def registered(monkeypatch):
    """The antivirus that Security Center has. ``None`` is a Windows without it."""
    asked = []

    def answer(*products):
        def read(context, name, query, summarize, timeout=0):
            asked.append(name)
            if products == (None,):
                raise Skipped("windows_no_answer")
            return summarize({"products": [{"Name": name} for name in products]})

        monkeypatch.setattr(windows, "read", read)
        return asked

    return answer


@pytest.mark.parametrize(
    ("names", "products", "count"),
    (
        (("McAfee LiveSafe", "Norton 360"), ("McAfee", "Norton 360", "Windows Defender"), 2),
        (("McAfee LiveSafe", "Norton 360"), (None,), 2),
        # What an uninstalled one left, or a product that does not watch the files.
        (("McAfee LiveSafe", "Norton Other"), ("Windows Defender", "McAfee"), 1),
        (("McAfee LiveSafe", "Norton Other"), ("Windows Defender",), 1),
        # A maker that writes its name in two ways, and a program for copies.
        (("G Data Antivirus", "GData Antivirus"), ("G DATA", "GData"), 1),
        (("Norton Ghost", "Avast Free Antivirus"), ("Avast Antivirus",), 1),
    ),
)
def test_two_antivirus_need_the_word_of_windows(registry, registered, names, products, count):
    registered(*products)
    install(registry, *((name, 100) for name in names))
    check = installed.check_installed(Context())
    assert check.values["antivirus"] == count
    assert check.status == ("warning" if count > 1 else "ok")


def test_windows_is_only_asked_when_there_may_be_two(registry, registered):
    asked = registered(None)
    install(registry, ("McAfee LiveSafe", 1), ("McAfee Total Protection", 1))
    installed.check_installed(Context())
    assert asked == []


def test_security_center_of_this_pc_answers():
    """Some Windows Server do not have it, and there the names are enough."""
    server = sys.getwindowsversion().product_type != 1
    try:
        assert isinstance(installed.registered(Context()), set)
    except Skipped as skipped:
        assert server and skipped.reason == "windows_no_answer"


def failures(monkeypatch, crashes=None, blue=None, off=None, days=30):
    """Days since each kind of failure began."""
    when = {k: (v, 0) for k, v in (("blue", blue), ("off", off)) if v is not None}
    log = {"blue": blue is not None, "off": 2 * (off is not None), "when": when, "days": days}
    monkeypatch.setattr(events, "read", lambda context: log)
    monkeypatch.setattr(closings, "read", lambda context: {"first": crashes, "days": days})


@pytest.mark.parametrize(
    ("began", "data", "found"),
    (
        ({}, "recent_no_failures", []),
        ({"crashes": 10}, "recent_found", ["Day 10", "Day 13"]),
        ({"blue": 10}, "recent_found", ["Day 10", "Day 13"]),
        ({"off": 11}, "recent_found", ["Day 13", "Day 14"]),
        ({"crashes": 20}, "recent_none", []),
        # It already failed when the log begins, so nobody knows since when.
        ({"crashes": 29}, "recent_unknown", []),
        ({"crashes": 29, "blue": 10}, "recent_found", ["Day 10", "Day 13"]),
    ),
)
def test_only_what_arrived_just_before_the_first_failure(registry, monkeypatch, began, data, found):
    install(registry, *((f"Day {n}", n) for n in (9, 10, 13, 14, 28)), ("No date", None))
    failures(monkeypatch, **began)
    context = Context(days=30)
    check = installed.check_recent(context)
    assert check.data == data and check.status == ("warning" if found else "ok")
    assert [name for name, _ in installed.recent(context.facts)] == found


def test_one_log_is_enough_and_without_both_it_is_skipped(registry, monkeypatch):
    def closed(context):
        raise Skipped("windows_no_answer")

    failures(monkeypatch, crashes=10)
    monkeypatch.setattr(events, "read", closed)
    install(registry, ("Day 10", 10))
    assert installed.check_recent(Context(days=30)).data == "recent_found"
    monkeypatch.setattr(closings, "read", closed)
    with pytest.raises(Skipped):
        installed.check_recent(Context(days=30))


def test_a_coincidence_is_always_only_to_watch():
    check = Check("recent", "recent_found", "warning", {"n": 9})
    (root,) = cause.causes(scan.ScanResult("full", 1, [check], mode="full"))
    assert (root.key, root.confidence) == ("recent", "to_watch")


def test_the_names_never_reach_the_report(registry, registered):
    registered("McAfee Secret", "Norton Secret")
    install(registry, ("Norton Secret", 1), ("McAfee Secret", 1))
    session = scan.ScanSession("slow_pc", (installed.STEP,))
    session.wait()
    assert len(installed.names(session.facts)) == 2
    from cruzdiag import details

    evidence = details.collect(session.facts, None)
    shown = json.dumps(session.result.to_dict()) + json.dumps(session.progress())
    for language in i18n.LANGUAGES:
        texts = i18n.load(language)
        shown += report.render(session.result, texts, language, Identity(), evidence=evidence)
    assert "Secret" not in shown


def test_closings_say_when_the_repeated_ones_began():
    row = {"Name": "a.exe", "Count": 3, "First": 12}
    once = {"Name": "b.exe", "Count": 1, "First": 25}
    assert closings.summarize({"days": 40, "programs": [row, once]}, 30)["first"] == 12
    assert closings.summarize({"days": 40, "programs": [once]}, 30)["first"] is None
    with pytest.raises(ValueError):
        closings.summarize({"days": 40, "programs": [row | {"First": -1}]}, 30)


# Settings of Windows

PLAN = "381b4222-f694-41f0-9685-ff5bb260df2e"


@pytest.fixture
def healthy(registry, tmp_path, monkeypatch):
    registry[tuning.PC, tuning.CONTROL] = {"SystemStartOptions": " NOEXECUTE=OPTIN  NOVGA"}
    registry[tuning.PC, tuning.MEMORY] = {"PagingFiles": [r"?:\pagefile.sys"]}
    registry[tuning.PC, tuning.PLAN_KEY] = {"ActivePowerScheme": PLAN}
    monkeypatch.setattr(windows, "SYSTEM", tmp_path)
    (tmp_path / "drivers" / "etc").mkdir(parents=True)
    return registry


def write_hosts(folder, text):
    (folder / "drivers" / "etc" / "hosts").write_text(text, "utf-8")


def found():
    check = tuning.check_settings(Context())
    return {name for name in tuning.SETTINGS if check.values.get(name)}


def test_a_healthy_pc_has_none(healthy, tmp_path):
    check = tuning.check_settings(Context())
    assert (check.data, check.status, check.values) == ("settings_fine", "ok", {"n": 8})
    write_hosts(tmp_path, "# 0.0.0.0 update.microsoft.com\n0.0.0.0 ads.example.com telemetry.x\n\n")
    healthy[tuning.USER, tuning.PROXY] = {"ProxyEnable": 0, "ProxyServer": "192.0.2.1:80"}
    most = rf"{tuning.PLAN_KEY}\{PLAN}\{tuning.MOST}"
    healthy[tuning.PC, most] = {"ACSettingIndex": 100}
    assert found() == set()


@pytest.mark.parametrize(
    ("root", "path", "values", "name"),
    (
        (tuning.PC, tuning.CONTROL, {"SystemStartOptions": " SAFEBOOT:NETWORK"}, "safe_mode"),
        (tuning.PC, tuning.CONTROL, {"SystemStartOptions": " NUMPROC=2"}, "boot_limits"),
        (tuning.PC, tuning.MEMORY, {"PagingFiles": []}, "no_page_file"),
        (tuning.PC, tuning.MEMORY, {"PagingFiles": [""]}, "no_page_file"),
        (
            tuning.PC,
            rf"{tuning.PLAN_KEY}\{PLAN}\{tuning.MOST}",
            {"ACSettingIndex": 50},
            "slow_processor",
        ),
        (tuning.USER, tuning.PROXY, {"ProxyEnable": 1, "ProxyServer": "192.0.2.1:80"}, "proxy"),
        (tuning.PC, tuning.UPDATES, {"NoAutoUpdate": 1}, "no_updates"),
        (tuning.PC, tuning.CLOCK, {"Type": "NoSync"}, "no_clock"),
    ),
)
def test_each_setting_is_one_cause(healthy, root, path, values, name):
    healthy[root, path] = values
    check = tuning.check_settings(Context())
    assert check.status == "warning" and check.values["n"] == 1 and found() == {name}
    (root,) = cause.causes(scan.ScanResult("full", 1, [check], mode="full"))
    assert root.key == f"setting_{name}" and root.evidence[0].data == f"setting_{name}.seen"
    for language in i18n.LANGUAGES:
        assert i18n.load(language, technician=True)[root.evidence[0].data]


@pytest.mark.parametrize(
    "line",
    (
        "0.0.0.0 update.microsoft.com",
        "127.0.0.1\tads.example.com fe2.update.microsoft.com # x",
        "0.0.0.0 WWW.MSFTCONNECTTEST.COM",
    ),
)
def test_hosts_that_block_windows(healthy, tmp_path, line):
    write_hosts(tmp_path, f"# Copyright\n{line}\n")
    assert found() == {"hosts"}


def test_what_windows_does_not_give_does_not_lose_the_others(healthy, monkeypatch):
    del healthy[tuning.PC, tuning.CONTROL]
    healthy[tuning.PC, tuning.CLOCK] = {"Type": "NoSync"}
    assert found() == {"no_clock"}

    def closed(root, path):
        raise Skipped("windows_no_answer")

    monkeypatch.setattr(windows, "values", closed)
    monkeypatch.setattr(tuning, "hosts", lambda: closed(0, ""))
    monkeypatch.setitem(tuning.SETTINGS, "hosts", tuning.hosts)
    with pytest.raises(Skipped):
        tuning.check_settings(Context())


def test_a_setting_may_be_behind_a_failure_of_the_network():
    values = dict.fromkeys(tuning.SETTINGS, 0) | {"n": 1, "proxy": 1}
    checks = [
        Check("windows_settings", "settings_found", "warning", values),
        Check("web", "pages_opened", "critical", {"n": 0, "total": 2}),
    ]
    web, proxy = cause.causes(scan.ScanResult("no_internet", 2, checks))
    assert (web.key, web.related, proxy.key) == ("web_critical", "setting_proxy", "setting_proxy")


def test_low_space_says_what_takes_it():
    sizes = dict(free=9, free_tenth=1, lose=0, lose_tenth=0, keep=0, keep_tenth=0)
    checks = [
        Check(
            "windows_disk", "drive_free", "critical", {"drive": "C", "free": 1, "size": 9, "n": 9}
        ),
        Check("temporary", "temporary_gb", "ok", {"n": 11}),
        Check("space", "space_found", "ok", sizes),
    ]
    (root,) = cause.causes(scan.ScanResult("low_disk", 3, checks))
    assert [seen.check for seen in root.evidence] == ["windows_disk", "temporary", "space"]


def test_this_pc_answers():
    context = Context()
    assert installed.check_installed(context).data == "installed_found"
    assert installed.programs(context)
    check = tuning.check_settings(context)
    assert check.data in ("settings_fine", "settings_found")
    assert not re.search(r"\d+\.\d+\.\d+", json.dumps(check.values))
