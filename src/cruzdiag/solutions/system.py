"""Everything that changes Windows is here, one small function for each thing.

Each one receives values that ``changes`` already checked, never a command. When Windows says no,
it raises ``Refused`` with the words of Windows.
"""

import contextlib
import ctypes
import functools
import http.client
import json
import subprocess
import time
import urllib.request
import winreg
from collections.abc import Sequence
from ctypes import POINTER, byref, c_float, c_int, c_void_p, c_wchar_p, wintypes
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from uuid import UUID

from cruzdiag import audio, network, windows
from cruzdiag.crash import log, reason

SHORT, LONG = 60, 120  # Seconds. Renewing an address may wait for a router that is slow.
RUNNING_ALREADY, NOT_STARTED = 1056, 1062  # What sc.exe answers when there is nothing to do.
OLDEST = 2026  # A web page cannot be older than this program.
SAME_TIME = 60  # Seconds that the error of the clock may move after the preview.
# The words of Windows, in letters that survive every terminal.
ANSWERED = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { WORK } catch {
  $m = ConvertTo-Json "$($_.Exception.Message)" -Compress
  [regex]::Replace($m, '[^ -~]', { '\u{0:x4}' -f [int]$args[0].Value[0] })
  exit 1
}
exit 0
"""


class Refused(Exception):
    """Windows did not allow a change. The text is only for the screen.

    ``key`` is a text of the catalog, when it was CruzDiag that stopped.
    """

    def __init__(self, text: str = "", key: str = "") -> None:
        super().__init__(text)
        self.key = key


class _Limits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION. Only ``flags`` is used."""

    _fields_ = [
        ("times", ctypes.c_int64 * 2),
        ("flags", wintypes.DWORD),
        ("sizes", ctypes.c_size_t * 2),
        ("processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("classes", wintypes.DWORD * 2),
        ("counters", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


KILL_WHEN_CLOSED, EXTENDED = 0x2000, 9


@functools.cache
def _together() -> tuple[ctypes.WinDLL, int | None]:
    """A job of Windows. When CruzDiag closes, also badly, Windows ends what is inside it."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = (c_void_p, c_wchar_p)
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, c_int, c_void_p, wintypes.DWORD)
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    job, limits = kernel.CreateJobObjectW(None, None), _Limits(flags=KILL_WHEN_CLOSED)
    size = ctypes.sizeof(limits)
    if job and kernel.SetInformationJobObject(job, EXTENDED, byref(limits), size):
        return kernel, job
    log.warning("solution: job not made: %s", ctypes.get_last_error())
    return kernel, None


def _output(command: Sequence[str], timeout: float) -> tuple[int, bytes]:
    """Run a command that never goes on without CruzDiag. Otherwise it could change Windows
    after someone undid that change."""
    kernel, job = _together()
    with subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        try:
            if job and not kernel.AssignProcessToJobObject(job, int(process._handle)):
                # It may have ended already, and then there is nothing to hold.
                log.warning("solution: not in the job: %s", ctypes.get_last_error())
            output, _ = process.communicate(timeout=timeout)
        except BaseException:
            process.kill()
            raise
    return process.returncode, output


def _run(command: Sequence[str], timeout: float) -> tuple[int, str]:
    name = command[0].rpartition("\\")[2]
    try:
        code, output = _output(command, timeout)
    except subprocess.TimeoutExpired as error:
        log.warning("solution: %s stopped after %s s", name, timeout)
        raise Refused(ctypes.FormatError(1460).strip()) from error  # ERROR_TIMEOUT
    except OSError as error:
        raise Refused(reason(error)) from error
    log.info("solution: %s ended with code %s", name, code)
    return code, output.decode("ascii", "replace")


def _powershell(work: str) -> None:
    program = windows.SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    script = windows.ONLY_WINDOWS + ANSWERED.replace("WORK", work)
    options = ["-NoProfile", "-NonInteractive", "-Command", script]
    code, output = _run([str(program), *options], SHORT)
    if code:
        text = f"PowerShell: {code}"
        with contextlib.suppress(ValueError):
            text = str(json.loads(output))
        raise Refused(text)


# Network. ``guid`` is the one that Windows gives to each adapter.
ONE = "$a = @(Get-NetAdapter -IncludeHidden | Where-Object InterfaceGuid -eq 'GUID')[0]; "


def set_adapter(guid: str, on: bool) -> None:
    verb = "Enable" if on else "Disable"
    _powershell(ONE.replace("GUID", guid) + f"$a | {verb}-NetAdapter -Confirm:$false")


def set_dns(guid: str, servers: Sequence[str]) -> None:
    """Without servers, the ones of the router."""
    listed = ", ".join(f"'{server}'" for server in servers)
    how = f"-ServerAddresses @({listed})" if servers else "-ResetServerAddresses"
    work = f"Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex {how}"
    _powershell(ONE.replace("GUID", guid) + work)


def forget_names() -> None:
    code, _ = _run([str(windows.SYSTEM / "ipconfig.exe"), "/flushdns"], SHORT)
    if code:
        raise Refused(f"ipconfig: {code}")


def renew_address() -> None:
    """Its code also fails because of an adapter without a cable, so the check has the last word."""
    _run([str(windows.SYSTEM / "ipconfig.exe"), "/renew"], LONG)


# Services
def _service(verb: str, name: str, *options: str, fine: Sequence[int] = ()) -> None:
    code, _ = _run([str(windows.SYSTEM / "sc.exe"), verb, name, *options], SHORT)
    if code and code not in fine:
        raise Refused(ctypes.FormatError(code).strip())


def set_service_start(name: str, start: str) -> None:
    words = {"automatic": "auto", "manual": "demand", "disabled": "disabled"}
    _service("config", name, "start=", words[start])


def set_service_state(name: str, state: str, now: str) -> None:
    if state == "running":
        verb = "continue" if now == "paused" else "start"
        _service(verb, name, fine=[RUNNING_ALREADY])
    else:
        _service({"stopped": "stop", "paused": "pause"}[state], name, fine=[NOT_STARTED])


# Firewall and power
def set_firewall(profile: str, on: bool) -> None:
    _powershell(f"Set-NetFirewallProfile -Name {profile} -Enabled {on}")


def set_power_plan(guid: str) -> None:
    plan = (ctypes.c_ubyte * 16).from_buffer_copy(UUID(guid).bytes_le)
    if code := windows.library("powrprof.dll").PowerSetActiveScheme(None, byref(plan)):
        raise Refused(ctypes.FormatError(code).strip())


# Registry. Only the marks that Task Manager writes.
def set_value(root: int, path: str, name: str, value: bytes | int | None) -> None:
    """Without a value, the mark is taken away."""
    try:
        with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
            if value is None:
                with contextlib.suppress(FileNotFoundError):
                    winreg.DeleteValue(key, name)
            else:
                kind = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_BINARY
                winreg.SetValueEx(key, name, 0, kind, value)
    except OSError as error:
        raise Refused(reason(error)) from error


# Clock
class _SystemTime(ctypes.Structure):
    _fields_ = [
        (name, wintypes.WORD)
        for name in ("year", "month", "weekday", "day", "hour", "minute", "second", "thousandth")
    ]


def clock_error() -> float:
    """Seconds that the clock is ahead of the date of a web page (behind, if negative).

    It is the page that the check already opens. It has no certificate, so it answers even when
    the date of this PC is years away.
    """
    address = network.PLAIN_PAGE[0]
    request = urllib.request.Request(address, headers={"Cache-Control": "no-cache"})
    try:
        start = time.monotonic()
        with urllib.request.urlopen(request, timeout=network.WEB_WAIT) as answer:
            took, now = time.monotonic() - start, datetime.now(UTC)
            if answer.read(200).strip() != network.PLAIN_PAGE[1]:
                raise ValueError("Another page answered")
            real = parsedate_to_datetime(answer.headers["Date"])
        if real.year < OLDEST:
            raise ValueError("Impossible date")
        return (now - real).total_seconds() - took / 2
    except (OSError, ValueError, TypeError, http.client.HTTPException) as error:
        log.warning("solution: time not read: %s", type(error).__name__)
        raise Refused(reason(error)) from error


def set_clock(expected: float) -> None:
    """``expected`` is the error that was shown. The date comes without encryption, so another
    network could answer something else later, and that is not what was confirmed."""
    error = clock_error()  # It waits for the page, so the time is read after it.
    if abs(error - expected) > SAME_TIME:
        raise Refused(key="solve.look_again")
    right = datetime.fromtimestamp(time.time() - error, UTC)
    value = _SystemTime(
        *(right.year, right.month, 0, right.day, right.hour, right.minute, right.second),
        right.microsecond // 1000,
    )
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel.SetSystemTime(byref(value)):
        raise Refused(ctypes.FormatError(ctypes.get_last_error()).strip())


# Sound. ``device`` is the code that Windows gives to an output, which has no name in it.
class _Sound(audio._Windows):
    """The same objects as the check, with the methods that change the volume."""

    METHODS = audio.METHODS | {
        "GetId": (5, POINTER(c_void_p)),
        "GetDevice": (5, c_wchar_p, POINTER(c_void_p)),
        "SetMasterVolumeLevelScalar": (7, c_float, c_void_p),
        "SetMute": (14, c_int, c_void_p),
    }

    def output(self, device: str = "") -> c_void_p:
        """That output, or the one in use."""
        enumerator = self.enumerator()
        if device:
            return self.get(enumerator, "GetDevice", device)
        return self.get(enumerator, "GetDefaultAudioEndpoint", audio.RENDER, 0)

    def change(self, device: str, method: str, value: float) -> None:
        output = self.output(device)
        control = self.get(output, "Activate", byref(audio.I_VOLUME), audio.IN_PROCESS, None)
        self.call(control, method, value, None)


def sound_output() -> str:
    try:
        with _Sound() as sound:
            text = c_void_p()
            sound.call(sound.output(), "GetId", byref(text))
            try:
                return ctypes.wstring_at(text.value)
            finally:
                ctypes.windll.ole32.CoTaskMemFree(text)
    except OSError as error:
        raise Refused(reason(error)) from error


def sound_volume(device: str) -> dict:
    """``percent`` and ``muted``."""
    try:
        with _Sound() as sound:
            return sound.volume(sound.output(device))
    except OSError as error:
        raise Refused(reason(error)) from error


def set_mute(device: str, on: bool) -> None:
    _change_sound(device, "SetMute", int(on))


def set_volume(device: str, percent: int) -> None:
    _change_sound(device, "SetMasterVolumeLevelScalar", percent / 100)


def _change_sound(device: str, method: str, value: float) -> None:
    try:
        with _Sound() as sound:
            sound.change(device, method, value)
    except OSError as error:
        raise Refused(reason(error)) from error
