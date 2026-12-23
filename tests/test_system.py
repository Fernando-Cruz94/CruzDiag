"""The pieces that talk to Windows. Nothing here goes out of this PC."""

import logging
import socket
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from cruzdiag import network, windows
from cruzdiag.model import Context, Skipped


def python(code, timeout=20, context=None):
    return (context or Context()).run([sys.executable, "-c", code], timeout)


def test_output_of_a_command():
    assert python("print('ready')").strip() == "ready"


def test_letters_that_are_not_ascii_do_not_break_the_reading():
    code = "import sys; sys.stdout.buffer.write(b'tiempo\\xa0<1m TTL=64')"
    assert python(code) == "tiempo\ufffd<1m TTL=64"


def test_command_that_does_not_exist_is_skipped(caplog, tmp_path):
    with pytest.raises(Skipped, match="windows_no_answer"):
        Context().run([str(tmp_path / "missing.exe"), "secret"], 1)
    assert caplog.messages == ["command missing.exe did not start: FileNotFoundError"]


def test_failed_command_leaves_its_code_but_not_its_output(caplog):
    caplog.set_level(logging.INFO, "cruzdiag")
    assert python("print('secret'); raise SystemExit(3)").strip() == "secret"
    (line,) = caplog.messages
    assert line.endswith("ended with code 3") and "secret" not in line


def test_command_that_takes_too_long_is_written(caplog):
    with pytest.raises(Skipped, match="too_long"):
        python("import time; time.sleep(20)", timeout=0.2)
    assert "stopped after 0.2 s" in caplog.text


def test_cancel_stops_a_command(caplog):
    context, start = Context(), time.monotonic()
    threading.Timer(0.2, context.cancel.set).start()
    with pytest.raises(Skipped):
        python("import time; time.sleep(20)", context=context)
    assert time.monotonic() - start < 5
    assert not caplog.messages  # The user did it, so it is not a failure.


def test_connection_that_opens_and_connection_that_does_not(monkeypatch):
    real, server = socket.create_connection, socket.create_server(("127.0.0.1", 0))
    port, asked = server.getsockname()[1], []

    def local(address, timeout):
        asked.append(address)
        return real(("127.0.0.1", port), timeout=timeout)

    def refused(address, timeout):
        raise ConnectionRefusedError

    with server:
        monkeypatch.setattr(network.socket, "create_connection", local)
        assert network.connects("192.0.2.1") and asked == [("192.0.2.1", 443)]
    monkeypatch.setattr(network.socket, "create_connection", refused)
    assert not network.connects("192.0.2.1")


@pytest.mark.parametrize(("code", "found"), [(0, True), (9003, False)])
def test_answer_of_the_windows_dns(monkeypatch, code, found):
    freed = []

    def query(name, kind, options, extra, record, reserved):
        assert (name.value, kind) == ("example.test", 1)
        record._obj.value = None if code else 1234
        return code

    def free(record, kind):
        freed.append(record.value)

    library = SimpleNamespace(DnsQuery_W=query, DnsFree=free)
    monkeypatch.setattr(network.ctypes, "WinDLL", lambda name: library)
    assert network.resolves("example.test") is found
    assert freed == ([] if code else [1234])


def test_windows_rejects_a_name_that_is_not_valid():
    assert not network.resolves("bad..name")  # The real function; it answers without asking.


@pytest.mark.parametrize(
    "reply",
    [
        b"not a web page\r\n\r\n",
        b"HTTP/1.1 abc\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nX: " + b"a" * 70_000 + b"\r\n\r\n",
        b"",
    ],
)
def test_a_device_that_does_not_speak_web_is_a_network_failure(monkeypatch, reply):
    """Some routers and sign-in pages answer anything. It is not an error of CruzDiag."""
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        for _ in range(2):
            client, _ = server.accept()
            with client:
                client.recv(4096)
                client.sendall(reply)

    threading.Thread(target=serve, daemon=True).start()
    address = f"http://127.0.0.1:{server.getsockname()[1]}/"
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setattr(network, "PLAIN_PAGE", (address, b"expected"))
    monkeypatch.setattr(network, "SECURE_PAGE", address)
    with server:
        assert (network.open_plain_page(), network.open_secure_page()) == ("failed", "failed")


def test_an_answer_that_is_not_understood_leaves_why_but_not_what(caplog, monkeypatch):
    context = Context()
    monkeypatch.setattr(context, "run", lambda command, timeout: "secret")
    with pytest.raises(Skipped, match="windows_no_answer"):
        windows.read(context, "disks", "", dict)
    assert caplog.messages == ["answer about disks not understood: JSONDecodeError"]
