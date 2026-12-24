"""DNS servers, sites and limits that the technician can change."""

import json

import pytest
from typer.testing import CliRunner

from cruzdiag import app, cli, cli_settings, disk, i18n, performance, scan, settings
from cruzdiag.model import Context, Limits

GB = disk.GB


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings("en"), path)
    return path


def run(path, *options):
    return CliRunner().invoke(cli.build(path), ["settings", *options])


def load(path):
    current, restored = settings.load(path)
    assert not restored
    return current


def test_dns_servers_replace_the_list_and_do_not_repeat(path):
    answer = run(path, "--dns-server", "9.9.9.9", "--dns-server", " 9.9.9.9 ")
    assert answer.exit_code == 0 and "9.9.9.9" in answer.output
    assert load(path).dns_servers == ["9.9.9.9"]


def test_sites_are_added_and_removed(path):
    run(path, "--add-site", "Intranet.Example.com/Staff area", "--add-site", "http://b.test:8080")
    assert load(path).test_sites == [
        "https://intranet.example.com/Staff%20area",
        "http://b.test:8080",
    ]
    assert run(path, "--remove-site", "http://b.test:8080").exit_code == 0
    assert len(load(path).test_sites) == 1


@pytest.mark.parametrize(
    ("site", "shown"),
    [
        ("ftp://a.test", "ftp://a.test"),
        ("https://user:secret@a.test", "[hidden]"),
        ("https://a.test/?key=secret", "[hidden]"),
    ],
)
def test_a_wrong_site_is_named_unless_it_can_have_a_password(path, site, shown):
    answer = run(path, "--add-site", site)
    assert answer.exit_code == 1 and shown in answer.output and "secret" not in answer.output


@pytest.mark.parametrize(
    "options",
    [
        ("--dns-server", "dns.example.com"),
        ("--dns-server", "0.0.0.0"),
        ("--dns-server", ""),
        ("--dns-server", "9.9.9.1", "--dns-server", "9.9.9.2")
        + ("--dns-server", "9.9.9.3", "--dns-server", "9.9.9.4"),
        ("--add-site", "ftp://a.test"),
        ("--add-site", "https://user:secret@a.test"),
        ("--add-site", "https://a.test/?key=1"),
        ("--add-site", "a.test & calc"),
        ("--add-site", "https://a.test:port"),
        ("--add-site", ""),
        tuple(x for n in range(6) for x in ("--add-site", f"s{n}.test")),
        ("--remove-site", "never-added.test"),
        ("--limit", "memory"),
        ("--limit", "memory=90,80"),
        ("--limit", "memory=90"),
        ("--limit", "memory=80,101"),
        ("--limit", "memory=80.5,90"),
        ("--limit", "disk-gb=10,50"),
        ("--limit", "battery=1,2"),
        ("--reset-tests", "--dns-server", "9.9.9.9"),
        ("--dns-server", "9.9.9.9", "--limit", "memory=90,80"),
    ],
)
def test_what_is_wrong_gives_a_reason_and_changes_nothing(path, tmp_path, options):
    before = path.read_text("utf-8")
    folder = tmp_path / "new"
    answer = run(path, *options, "--reports-folder", str(folder))
    assert answer.exit_code == 1 and "Nothing was changed" in answer.output, answer.output
    assert path.read_text("utf-8") == before and not folder.exists()


def test_a_command_to_copy_cannot_carry_another_one():
    site = settings.clean_site("https://a.test/x&calc|dir;$(calc)`\"'")
    assert not set(site) & set("&|;$()`\"' ")


def test_limits_are_saved_shown_and_reset(path):
    answer = run(path, "--limit", "memory=70,80", "--limit", "disk-percent=30,20")
    assert answer.exit_code == 0 and "Warning 70, Critical 80" in answer.output
    found = settings.limits(load(path))
    assert found == Limits(memory=(70, 80), disk_percent=(30, 20))
    run(path, "--add-site", "a.test")
    assert run(path, "--reset-tests").exit_code == 0
    assert load(path) == settings.Settings("en")


def test_other_settings_are_kept(path, tmp_path):
    run(path, "--reports-folder", str(tmp_path))
    run(path, "--limit", "processor=50,60")
    assert load(path).reports_folder == str(tmp_path)


@pytest.mark.parametrize(
    "wrong",
    [
        {"dns_servers": []},
        {"dns_servers": "1.1.1.1"},
        {"dns_servers": [1]},
        {"test_sites": ["a.test & calc"]},
        {"limits": {"memory": [90, 80]}},
        {"limits": {"memory": 90}},
        {"limits": {"other": [1, 2]}},
        {"limits": []},
    ],
)
def test_a_file_with_wrong_values_restores_defaults(path, wrong):
    path.write_text(json.dumps(wrong), encoding="utf-8")
    assert settings.load(path) == (settings.Settings(), True)


def test_a_limit_changes_the_status(monkeypatch):
    strict = Context(Limits(disk_percent=(60, 50), disk_gb=(400, 300), memory=(1, 2)))
    drive = disk.Drive("C", 500 * GB, 260 * GB)
    assert (drive.status(Limits()), drive.status(strict.limits)) == ("ok", "warning")
    assert performance.check_memory(strict).status == "critical"


def test_the_scan_of_the_terminal_uses_the_limits(path, monkeypatch):
    used = []

    class Stop(Exception): ...

    def session(name, steps, record, limits, mode):
        used.append(limits)
        raise Stop

    run(path, "--limit", "memory=70,80")
    monkeypatch.setattr(scan, "ScanSession", session)
    CliRunner().invoke(cli.build(path), ["scan", "low-disk"])
    assert used == [Limits(memory=(70, 80))]


def test_the_client_always_uses_the_default_limits(path, tmp_path, monkeypatch):
    run(path, "--limit", "memory=1,2")
    current = load(path)
    current.agree()
    settings.save(current, path)
    monkeypatch.setitem(scan.PLANS, "slow_pc", ())
    api = app.Api(path, tmp_path)
    monkeypatch.setattr(scan.ScanSession, "progress", lambda self: {})
    api.start_scan("slow_pc", "quick")
    assert api._session._context.limits == Limits()
    api.set_language("es")  # Saving from the window keeps what the technician chose.
    assert load(path).limits == {"memory": [1, 2]}


def test_every_limit_has_its_name():
    texts = i18n.load("en", technician=True)
    for name, shown in cli_settings.LIMITS.items():
        assert f"tech.limit_{name}" in texts and shown in texts["tech.limit_help"]
