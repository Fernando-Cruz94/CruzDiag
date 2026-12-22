"""A DNS server and web pages of this PC take the place of the real ones."""

import http.server
import json
import logging
import re
import socket
import threading
from pathlib import Path

import dns.message
import dns.rrset
import pytest
from typer.testing import CliRunner

from cruzdiag import cause, cli, compare, i18n, network, scan, settings
from cruzdiag.model import Check, Step

HERE = "127.0.0.1"


@pytest.fixture
def dns_server(monkeypatch):
    """Answers like ``mode``: found, empty, or silent for the first ``lost`` questions."""
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind((HERE, 0))
    state = {"mode": "found", "lost": 0, "asked": 0}

    def answer():
        while True:
            try:
                data, sender = server.recvfrom(2048)
            except OSError:
                return
            state["asked"] += 1
            if state["asked"] <= state["lost"]:
                continue
            question = dns.message.from_wire(data)
            reply = dns.message.make_response(question)
            if state["mode"] == "found":
                name = question.question[0].name
                reply.answer.append(dns.rrset.from_text(name, 60, "IN", "A", "192.0.2.1"))
            server.sendto(reply.to_wire(), sender)

    threading.Thread(target=answer, daemon=True).start()
    monkeypatch.setattr(compare, "PORT", server.getsockname()[1])
    monkeypatch.setattr(compare, "WAIT", 0.3)
    yield state
    server.close()


def test_a_server_that_answers(dns_server):
    assert compare.ask_servers([HERE]) == {HERE: True}


def test_a_lost_question_is_asked_again(dns_server):
    dns_server["lost"] = 1
    assert compare.ask_servers([HERE]) == {HERE: True}
    assert dns_server["asked"] == 2


def test_servers_that_do_not_help(dns_server):
    dns_server["mode"] = "empty"
    assert compare.ask_servers([HERE]) == {HERE: False}
    dns_server["lost"] = 99
    assert compare.ask_servers([HERE]) == {HERE: False}


@pytest.fixture
def web(monkeypatch):
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(int(self.path.strip("/")))
            self.send_header("Location", "http://192.0.2.1/")
            self.end_headers()

        def log_message(self, *args): ...

    server = http.server.ThreadingHTTPServer((HERE, 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "*")
    yield f"http://{HERE}:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_sites(web, caplog):
    caplog.set_level(logging.INFO, "cruzdiag")
    with socket.socket() as free:
        free.bind((HERE, 0))
        closed = f"http://{HERE}:{free.getsockname()[1]}"
    expected = {
        f"{web}/200": "open",
        f"{web}/302": "open",  # It answers; the other page is not opened.
        f"{web}/401": "open",
        f"{web}/503": "error",
        closed: "no_answer",
        "https://cruzdiag-test.invalid": "no_name",
    }
    assert compare.open_sites(expected) == expected
    assert caplog.messages == ["own sites: 3 of 6 open"]


def test_a_site_with_a_bad_certificate(monkeypatch):
    class Opener:
        def open(self, *args, **kwargs):
            raise compare.urllib.error.URLError(compare.ssl.SSLCertVerificationError())

    monkeypatch.setattr(compare.urllib.request, "build_opener", lambda *args: Opener())
    assert compare.open_sites(["https://a.test"]) == {"https://a.test": "certificate"}


SITE = "https://intranet.example.com"


def run(tmp_path, monkeypatch, dns_found=3, sites=(), servers=None, language="en", web="ok"):
    """Whole command with simulated layers. ``servers`` is what the other DNS servers say."""
    path = tmp_path / "settings.json"
    folder = str(tmp_path / "reports")
    current = settings.Settings(language, reports_folder=folder, test_sites=list(sites))
    settings.save(current, path)
    status = {3: "ok", 0: "critical"}.get(dns_found, "warning")
    checks = (
        Check("internet_ip", "ping_blocked", "ok"),
        Check("dns", "names_found", status, {"n": dns_found, "total": 3}),
        Check("web", "pages_opened", web, {"n": 2 if web == "ok" else 0, "total": 2}),
    )
    steps = tuple(Step(c.name, lambda context, c=c: c, 1, 5, layer=True) for c in checks)
    monkeypatch.setitem(scan.PLANS, "no_internet", steps)
    asked = []
    monkeypatch.setattr(compare, "ask_servers", lambda found: asked.append(found) or servers)
    monkeypatch.setattr(
        compare,
        "open_sites",
        lambda found: (
            asked.append(found) or {s: "no_answer" if s == SITE else "open" for s in found}
        ),
    )
    answer = CliRunner().invoke(cli.build(path), ["scan", "--save"], env={"COLUMNS": "200"})
    assert answer.exit_code == 0, answer.output
    (saved,) = (tmp_path / "reports").iterdir()
    return answer.output, asked, saved.read_text("utf-8")


@pytest.mark.parametrize("language", i18n.LANGUAGES)
@pytest.mark.parametrize(
    ("servers", "key", "command"),
    [
        ({"1.1.1.1": False, "8.8.8.8": True}, "dns_this_pc", "ipconfig /all"),
        (
            {"1.1.1.1": False, "8.8.8.8": False},
            "dns_blocked",
            "nslookup www.microsoft.com 1.1.1.1",
        ),
    ],
)
def test_the_other_servers_decide_the_cause(tmp_path, monkeypatch, language, servers, key, command):
    output, asked, report = run(tmp_path, monkeypatch, 0, servers=servers, language=language)
    texts = i18n.load(language, technician=True)
    assert asked == [["1.1.1.1", "8.8.8.8"]]
    assert f"{texts['root.title']}: {texts[f'{key}.title']}" in output
    assert texts["dns_critical.title"] not in output and f"    {command}" in output.splitlines()
    assert "8.8.8.8" in output and "8.8.8.8" not in report


def test_the_other_servers_are_only_asked_when_dns_fails(tmp_path, monkeypatch):
    _, asked, _ = run(tmp_path, monkeypatch)
    assert asked == []


def test_dns_that_answers_sometimes_keeps_its_cause():
    root = cause.Cause("dns_warning", "dns", "x")
    assert cause.compare_dns(root, {"1.1.1.1": True}) is root


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_a_closed_site_does_not_blame_the_internet(tmp_path, monkeypatch, language):
    output, _, report = run(
        tmp_path, monkeypatch, sites=(SITE, "https://b.test"), language=language
    )
    texts = i18n.load(language, technician=True)
    assert texts["tech.sites_closed"].format(n=1) in output
    assert texts["done.none"] not in output and texts["root.title"] not in output
    assert f"{texts['root.main']}: {texts['own_site.title']}" in output
    assert f"    curl.exe -I {SITE}" in output.splitlines()
    assert "intranet" not in report and "b.test" not in report


def test_open_sites_leave_the_result_as_it_is(tmp_path, monkeypatch):
    output, _, _ = run(tmp_path, monkeypatch, sites=("https://b.test",))
    assert "No problems found." in output and "https://b.test   Opens" in output


def test_sites_are_not_tested_after_an_earlier_failure(tmp_path, monkeypatch):
    output, asked, _ = run(tmp_path, monkeypatch, 0, sites=(SITE,), servers={"1.1.1.1": True})
    assert asked == [["1.1.1.1", "8.8.8.8"]] and SITE not in output


def test_the_web_layer_stays_as_the_cause(tmp_path, monkeypatch):
    output, _, _ = run(tmp_path, monkeypatch, sites=(SITE,), web="critical")
    texts = i18n.load("en", technician=True)
    assert texts["web_critical.title"] in output and texts["own_site.title"] not in output


def test_it_changes_nothing_in_windows():
    code = Path(compare.__file__).read_text("utf-8")
    assert not re.search(r"subprocess|winreg|import os|\.run\(", code)
    assert json.dumps(network.TEST_NAMES).count(compare.NAME) == 1
