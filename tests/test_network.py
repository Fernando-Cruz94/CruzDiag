"""Every failure is simulated: these tests do not use the network.

Addresses belong to the ranges reserved for documentation (RFC 5737).
"""

import io
import json
import ssl
import sys
import time
import urllib.error

import pytest

from cruzdiag import i18n, network, scan
from cruzdiag.model import Context, Skipped

ROUTER = "192.0.2.1"
REPLY = f"Reply from {ROUTER}: bytes=32 time=1ms TTL=64\r\n"
SPANISH = f"Respuesta desde {ROUTER}: bytes=32 tiempo<1m TTL=64\r\n"
UNREACHABLE = "Reply from 192.0.2.50: Destination host unreachable.\r\n"


def adapter(index=7, kind=6, connected=True, physical=True, enabled=True):
    return {
        "InterfaceIndex": index,
        "ConnectorPresent": physical,
        "MediaConnectState": 1 if connected else 2,
        "InterfaceAdminStatus": 1 if enabled else 2,
        "InterfaceType": kind,
    }


def address(value="192.0.2.50", index=7, state=4):
    return {"InterfaceIndex": index, "IPAddress": value, "AddressState": state, "Store": 1}


def route(hop=ROUTER, index=7, metric=25, store=1):
    return {
        "InterfaceIndex": index,
        "NextHop": hop,
        "RouteMetric": 0,
        "InterfaceMetric": metric,
        "Store": store,
    }


def context(adapters=None, addresses=None, routes=None):
    raw = {
        "adapters": [adapter()] if adapters is None else adapters,
        "addresses": [address()] if addresses is None else addresses,
        "routes": [route()] if routes is None else routes,
    }
    ready = Context()
    ready.facts["network"] = network.summarize(raw)
    return ready


def answer(check):
    assert f"data.{check.data}" in i18n.load("en")
    return check.data, check.status


@pytest.mark.parametrize(
    ("adapters", "expected"),
    [
        ([], ("no_adapter", "critical")),
        ([adapter(enabled=False, connected=False)], ("adapter_disabled", "critical")),
        ([adapter(kind=71, connected=False)], ("not_connected", "critical")),
        ([adapter(kind=71)], ("wifi_connected", "ok")),
        ([adapter()], ("cable_connected", "ok")),
        ([adapter(kind=243)], ("connected", "ok")),
        # A virtual adapter without a route is not a connection.
        ([adapter(kind=71, connected=False), adapter(23, physical=False)],
         ("not_connected", "critical")),
    ],
)  # fmt: skip
def test_adapter(adapters, expected):
    assert answer(network.check_adapter(context(adapters))) == expected


@pytest.mark.parametrize(
    ("addresses", "expected"),
    [
        ([address()], ("assigned", "ok")),
        ([address("169.254.10.10")], ("automatic_address", "critical")),
        ([address("169.254.10.10"), address()], ("assigned", "ok")),
        ([address(index=15)], ("no_address", "critical")),
        ([address(state=2)], ("no_address", "critical")),
        ([], ("no_address", "critical")),
    ],
)
def test_local_ip(addresses, expected):
    assert answer(network.check_local_ip(context(addresses=addresses))) == expected


def test_router_of_the_real_adapter_wins_over_a_vpn():
    vpn = [route("198.51.100.1", index=30, metric=1), route()]
    ready = context([adapter(), adapter(30, 53, physical=False)], routes=vpn)
    assert ready.facts["network"]["router"] == ROUTER


def test_an_unrelated_adapter_cannot_supply_the_ip_or_router():
    ready = context(
        [adapter(), adapter(30)],
        [address(index=30)],
        [route("0.0.0.0"), route(index=30, metric=100)],
    )
    assert network.check_local_ip(ready).data == "no_address"
    assert network.check_router(ready).data == "direct_connection"


def test_invalid_router_response_is_skipped_before_ping(monkeypatch):
    raw = {"adapters": [adapter()], "addresses": [address()], "routes": [route("invalid")]}
    monkeypatch.setattr(Context, "run", lambda *a, **k: json.dumps(raw))
    with pytest.raises(Skipped):
        network.read_network(Context())


@pytest.mark.parametrize(
    ("routes", "expected"),
    [
        ([], ("no_router", "critical")),
        ([route(store=0)], ("no_router", "critical")),
        ([route("0.0.0.0")], ("direct_connection", "ok")),
    ],
)
def test_router_without_ping(routes, expected):
    assert answer(network.check_router(context(routes=routes))) == expected


@pytest.mark.parametrize(
    ("output", "count"),
    [
        (REPLY * 4, 4),
        (SPANISH * 3 + "Tiempo de espera agotado", 3),
        (UNREACHABLE * 4, 0),
        ("Request timed out.\r\n" * 4, 0),
        ("", 0),
    ],
)
def test_ping_counts_only_real_replies(monkeypatch, output, count):
    ready = Context()
    monkeypatch.setattr(ready, "run", lambda command, timeout: output)
    assert network.ping(ready, ROUTER) == count


@pytest.mark.parametrize(
    ("count", "connects", "expected"),
    [
        (4, False, ("replies", "ok")),
        (2, False, ("replies", "warning")),
        (0, True, ("ping_blocked", "ok")),
        (0, False, ("replies", "critical")),
    ],
)
def test_internet_ip(monkeypatch, count, connects, expected):
    monkeypatch.setattr(network, "ping", lambda *args: count)
    monkeypatch.setattr(network, "connects", lambda ip: connects)
    assert answer(network.check_internet_ip(Context())) == expected


@pytest.mark.parametrize(
    ("found", "status"), [((1, 1), "ok"), ((0, 1), "warning"), ((0, 0), "critical")]
)
def test_dns(monkeypatch, found, status):
    names = dict(zip(network.TEST_NAMES, map(bool, found), strict=True))
    monkeypatch.setattr(network, "resolves", names.get)
    assert answer(network.check_dns(Context())) == ("names_found", status)


def test_dns_server_that_never_answers_is_a_failure(monkeypatch):
    monkeypatch.setattr(network, "DNS_WAIT", 0.2)
    monkeypatch.setattr(network, "resolves", lambda name: time.sleep(3))
    assert network.check_dns(Context()).status == "critical"


@pytest.mark.parametrize(
    ("plain", "secure", "expected"),
    [
        ("ok", "ok", ("pages_opened", "ok")),
        ("ok", "failed", ("pages_opened", "warning")),
        ("failed", "failed", ("pages_opened", "critical")),
        ("sign_in", "certificate", ("sign_in", "critical")),
        ("ok", "certificate", ("certificate", "warning")),
    ],
)
def test_web(monkeypatch, plain, secure, expected):
    monkeypatch.setattr(network, "open_plain_page", lambda: plain)
    monkeypatch.setattr(network, "open_secure_page", lambda: secure)
    assert answer(network.check_web(Context())) == expected


def http_error(code):
    return urllib.error.HTTPError("http://example.test", code, "", {}, None)


BAD_CERTIFICATE = urllib.error.URLError(ssl.SSLCertVerificationError())


@pytest.mark.parametrize(
    ("result", "plain", "secure"),
    [
        (b"Microsoft Connect Test", "ok", "ok"),
        (b"<html>Hotel Wi-Fi</html>", "sign_in", "ok"),
        (http_error(302), "sign_in", "ok"),
        (http_error(511), "sign_in", "failed"),
        (http_error(403), "failed", "ok"),
        (http_error(503), "failed", "failed"),
        (BAD_CERTIFICATE, "failed", "certificate"),
        (TimeoutError(), "failed", "failed"),
    ],
)
def test_pages(monkeypatch, result, plain, secure):
    class Opener:
        def open(self, *args, **kwargs):
            if isinstance(result, Exception):
                raise result
            return io.BytesIO(result)

    monkeypatch.setattr(network.urllib.request, "build_opener", lambda *args: Opener())
    assert (network.open_plain_page(), network.open_secure_page()) == (plain, secure)


NO_TEXT = [
    json.dumps({"adapters": [adapter()], "addresses": [address(None)], "routes": [route()]}),
    json.dumps({"adapters": [adapter()], "addresses": [address()], "routes": [route(None)]}),
]


@pytest.mark.parametrize("output", ["", "Access denied", "[]", '{"adapters": null}', *NO_TEXT])
def test_unreadable_windows_data_is_skipped(monkeypatch, output):
    ready = Context()
    monkeypatch.setattr(ready, "run", lambda command, timeout: output)
    with pytest.raises(Skipped):
        network.read_network(ready)


def test_windows_is_asked_only_once_when_it_does_not_answer(monkeypatch):
    commands = []

    def run(self, command, timeout):
        commands.append(command[0])
        if "powershell" in command[0]:
            raise Skipped("too_long")
        return REPLY * 4

    monkeypatch.setattr(Context, "run", run)
    session = scan.ScanSession("no_internet", network.STEPS[:4])
    session.wait()
    assert [c.data for c in session.result.checks] == ["too_long"] * 3 + ["replies"]
    assert sum("powershell" in command for command in commands) == 1


def test_a_command_is_stopped_when_time_runs_out():
    start = time.monotonic()
    with pytest.raises(Skipped, match="too_long"):
        Context().run([sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.3)
    assert time.monotonic() - start < 5


def scan_with(monkeypatch, pings, connects=False, found=True, page="ok"):
    """Whole scan with a simulated network. ``pings`` gives the replies of each address."""
    raw = {"adapters": [adapter()], "addresses": [address()], "routes": [route()]}

    def run(self, command, timeout):
        return REPLY * pings[command[-1]] if "ping" in command[0] else json.dumps(raw)

    monkeypatch.setattr(Context, "run", run)
    monkeypatch.setattr(network, "connects", lambda ip: connects)
    monkeypatch.setattr(network, "resolves", lambda name: found)
    monkeypatch.setattr(network, "open_plain_page", lambda: page)
    monkeypatch.setattr(network, "open_secure_page", lambda: page)
    session = scan.ScanSession("no_internet", network.STEPS)
    session.wait()
    return session.result


def test_healthy_network(monkeypatch):
    result = scan_with(monkeypatch, {ROUTER: 4, "1.1.1.1": 4})
    assert result.count("ok") == 6 and not result.offline


def test_silent_router_is_not_blamed_when_internet_works(monkeypatch):
    result = scan_with(monkeypatch, {ROUTER: 0, "1.1.1.1": 4})
    assert answer(result.checks[2]) == ("ping_ignored", "ok")
    assert result.count("ok") == 6


def test_silent_router_is_critical_when_there_is_no_internet(monkeypatch):
    result = scan_with(monkeypatch, {ROUTER: 0, "1.1.1.1": 0})
    assert [c.status for c in result.checks[2:]] == ["critical"] * 2 + ["not_tested"] * 2
    assert result.offline


def test_wrong_dns_is_found(monkeypatch):
    result = scan_with(monkeypatch, {ROUTER: 4, "1.1.1.1": 4}, found=False)
    assert [c.status for c in result.checks[3:]] == ["ok", "critical", "not_tested"]


def test_results_never_carry_addresses(monkeypatch):
    result = scan_with(monkeypatch, {ROUTER: 4, "1.1.1.1": 4})
    text = json.dumps(result.to_dict())
    assert "192.0.2" not in text
    assert all(isinstance(v, int) for c in result.checks for v in c.values.values())


def test_only_reading_commands_are_used():
    forbidden = ("Set-", "New-", "Remove-", "Enable-", "Disable-", "Restart-", "Invoke-", "Clear-")
    assert not any(word in network.QUERY for word in forbidden)


def test_answers_that_make_no_sense_are_not_used():
    raw = {"adapters": [adapter()], "addresses": [address()], "routes": [route()]}
    network.summarize(raw)
    for part, key, value in (
        ("adapters", "InterfaceIndex", "7"),
        ("adapters", "ConnectorPresent", "true"),
        ("adapters", "InterfaceType", None),
        ("addresses", "Store", None),
        ("routes", "RouteMetric", "0"),
    ):
        with pytest.raises(ValueError):
            network.summarize(raw | {part: [raw[part][0] | {key: value}]})
