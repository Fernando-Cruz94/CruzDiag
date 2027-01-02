"""Everything that changes Windows is here, one small function for each thing.

Each one receives values that ``changes`` already checked, never a command. When Windows says no,
it raises ``Refused`` with the words of Windows.
"""

import concurrent.futures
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
from ctypes import POINTER, byref, c_float, c_int, c_uint64, c_ulong, c_void_p, c_wchar_p, wintypes
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import UUID

import psutil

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
SUSPENDED = 0x4  # Opened, but it does nothing until ``NtResumeProcess``.


@functools.cache
def _together() -> tuple[ctypes.WinDLL, int]:
    """A job of Windows. When CruzDiag closes, also badly, Windows ends what is inside it.

    Raises OSError.
    """
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = (c_void_p, c_wchar_p)
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, c_int, c_void_p, wintypes.DWORD)
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    job, limits = kernel.CreateJobObjectW(None, None), _Limits(flags=KILL_WHEN_CLOSED)
    size = ctypes.sizeof(limits)
    if not job or not kernel.SetInformationJobObject(job, EXTENDED, byref(limits), size):
        raise ctypes.WinError(ctypes.get_last_error())
    return kernel, job


def _start(process: subprocess.Popen) -> None:
    """Put it in the job, and only then let it work. Raises OSError."""
    kernel, job = _together()
    handle = wintypes.HANDLE(int(process._handle))
    if not kernel.AssignProcessToJobObject(job, handle):
        raise ctypes.WinError(ctypes.get_last_error())
    native = windows.library("ntdll.dll")
    if status := native.NtResumeProcess(handle):
        raise ctypes.WinError(native.RtlNtStatusToDosError(status))


def _output(command: Sequence[str], timeout: float) -> tuple[int, bytes]:
    """Run a command that never goes on without CruzDiag. Otherwise it could change Windows
    after someone undid that change. Raises OSError, and then it did nothing."""
    with subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW | SUSPENDED,
    ) as process:
        try:
            _start(process)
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


LOCAL_APPDATA = 0x1C  # SHGetFolderPath


# Disk. Only the drive of Windows, and only the closed list of ``places``.
def _windows_drive() -> str:
    return windows.HOME.anchor


def free_space() -> int:
    try:
        return psutil.disk_usage(_windows_drive()).free
    except OSError as error:
        raise Refused(reason(error)) from error


def local_folder() -> Path:
    """It asks Windows, because a variable could have been changed and lead to anything."""
    text = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, LOCAL_APPDATA, None, 0, text):
        raise Refused("")
    return Path(text.value)


class _Bin(ctypes.Structure):
    """SHQUERYRBINFO"""

    _fields_ = [("size", wintypes.DWORD), ("bytes", ctypes.c_int64), ("items", ctypes.c_int64)]


SILENT = 0x7  # No question, progress or sound. CruzDiag already asked.


def recycle_bin_size() -> int:
    """Of this user. The ones of the others are not ours to empty."""
    found = _Bin(size=ctypes.sizeof(_Bin))
    if ctypes.windll.shell32.SHQueryRecycleBinW(c_wchar_p(_windows_drive()), byref(found)):
        return 0  # It has never been used.
    return found.bytes


def empty_recycle_bin() -> None:
    if not recycle_bin_size():
        return
    code = ctypes.windll.shell32.SHEmptyRecycleBinW(None, c_wchar_p(_windows_drive()), SILENT)
    if code:
        raise Refused(ctypes.FormatError(code).strip())


CLEANERS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\VolumeCaches"
I_CLEANER = audio._guid("8fce5227-04da-11d1-a004-00805f8abe06")  # IEmptyVolumeCache
NOTHING_TO_CLEAN = 1  # S_FALSE


class _Cleaner(audio._Windows):
    """The cleaners that Disk Cleanup and Settings use. Each one belongs to Windows."""

    METHODS = {
        "Initialize": (3, c_void_p, c_wchar_p, *[POINTER(c_void_p)] * 2, POINTER(c_ulong)),
        "GetSpaceUsed": (4, POINTER(c_uint64), c_void_p),
        "Purge": (5, c_uint64, c_void_p),
        "Deactivate": (7, POINTER(c_ulong)),
    }

    def answer(self, item: c_void_p, method: str, *values: object) -> int:
        """Like ``call``, when the code also says something if it is not an error."""
        position, *types = self.METHODS[method]
        code = ctypes.WINFUNCTYPE(ctypes.c_long, *types)(position, method)(item, *values)
        if code < 0:
            raise ctypes.WinError(code)
        return code

    def use(self, name: str, purge: bool) -> int:
        """Bytes that it finds on the drive of Windows, and clean them if asked."""
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{CLEANERS}\{name}") as key:
            kind, item = audio.GUID(), c_void_p()
            ctypes.oledll.ole32.CLSIDFromString(
                c_wchar_p(winreg.QueryValue(key, None)), byref(kind)
            )
            ctypes.oledll.ole32.CoCreateInstance(
                byref(kind), None, audio.IN_PROCESS, byref(I_CLEANER), byref(item)
            )
            self._objects.append(item)
            texts, flags, used = (c_void_p(), c_void_p()), c_ulong(), c_uint64()
            ready = self.answer(
                *(item, "Initialize", int(key), _windows_drive()),
                *(*map(byref, texts), byref(flags)),
            )
            for text in texts:
                ctypes.windll.ole32.CoTaskMemFree(text)
            if ready == NOTHING_TO_CLEAN:
                return 0
            try:
                self.answer(item, "GetSpaceUsed", byref(used), _listener())
                if purge and used.value:
                    self.answer(item, "Purge", used.value, _listener())
            finally:
                self.answer(item, "Deactivate", byref(flags))
            return used.value


@functools.cache
def _listener() -> c_void_p:
    """The object that a cleaner tells its progress to. It only answers "go on"."""
    call, long = ctypes.WINFUNCTYPE, ctypes.c_long

    def same(this, wanted, found):
        found[0] = this
        return 0

    methods = (
        call(long, c_void_p, c_void_p, POINTER(c_void_p))(same),
        *[call(c_ulong, c_void_p)(lambda this: 1)] * 2,
        call(long, c_void_p, c_uint64, c_ulong, c_void_p)(lambda *progress: 0),
        call(long, c_void_p, c_uint64, c_uint64, c_ulong, c_void_p)(lambda *progress: 0),
    )
    table = (c_void_p * 5)(*(ctypes.cast(method, c_void_p).value for method in methods))
    listener = (c_void_p * 1)(ctypes.addressof(table))
    _listener.kept = methods, table, listener  # Windows has their addresses.
    return c_void_p(ctypes.addressof(listener))


def _use_cleaner(name: str, purge: bool) -> int:
    def use() -> int:
        with _Cleaner() as cleaner:
            return cleaner.use(name, purge)

    # It needs a thread that nobody prepared in another way. This one waits for it.
    with concurrent.futures.ThreadPoolExecutor(1) as alone:
        return alone.submit(use).result()


def cleaner_size(name: str) -> int:
    """0 if this Windows does not have it."""
    try:
        return _use_cleaner(name, purge=False)
    except OSError as error:
        log.warning("cleaner not read: %s", type(error).__name__)
        return 0


def run_cleaner(name: str) -> None:
    try:
        _use_cleaner(name, purge=True)
    except FileNotFoundError:
        return
    except OSError as error:
        raise Refused(reason(error)) from error


# Programs. Only the browsers of ``places``, when the technician accepts it.
CLOSING = 20  # Seconds that a program has to close.
WM_CLOSE = 0x10


def _session(process: int) -> int:
    found = wintypes.DWORD()
    return found.value if ctypes.windll.kernel32.ProcessIdToSessionId(process, byref(found)) else -1


def _running(program: str) -> list[psutil.Process]:
    """Of this session. The cache of another user is not cleaned."""
    here = _session(psutil.Process().pid)
    return [
        process
        for process in psutil.process_iter(["name"])
        if (process.info["name"] or "").casefold() == program and _session(process.pid) == here
    ]


def is_running(program: str) -> bool:
    return bool(_running(program))


def _windows_of(processes: Sequence[psutil.Process]) -> list[int]:
    found, numbers, user = [], {process.pid for process in processes}, ctypes.windll.user32

    def look(window: int, _: int) -> bool:
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(window), byref(owner))
        if owner.value in numbers and user.IsWindowVisible(wintypes.HWND(window)):
            found.append(window)
        return True

    user.EnumWindows(ctypes.WINFUNCTYPE(c_int, wintypes.HWND, wintypes.LPARAM)(look), 0)
    return found


def close_program(program: str) -> None:
    """As with the X of its windows, so it can still ask about what is not saved.

    Some browsers stay open without a window. Those have nothing to ask, so they are ended.
    """
    end = time.monotonic() + CLOSING
    for window in _windows_of(_running(program)):
        ctypes.windll.user32.PostMessageW(wintypes.HWND(window), WM_CLOSE, 0, 0)
    while _windows_of(left := _running(program)):
        if time.monotonic() > end:
            raise Refused(key="solve.still_open")
        time.sleep(0.5)
    psutil.wait_procs(left, 3)
    # Someone may have opened it again meanwhile. Only what was just looked at is ended.
    if _windows_of(left := _running(program)):
        raise Refused(key="solve.still_open")
    for process in left:
        with contextlib.suppress(psutil.Error):
            process.terminate()
    psutil.wait_procs(left, 5)
    if is_running(program):
        raise Refused(key="solve.still_open")
