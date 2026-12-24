"""Runs the long tools of Windows for the Deep mode. The client edition does not include it.

A tool never outlives CruzDiag: Windows itself ends it when the scan is cancelled, when the time
runs out or when the program closes, even if it closes badly.
"""

import contextlib
import ctypes
import os
import re
import subprocess
import threading
import time
from collections.abc import Iterator
from ctypes import wintypes
from functools import cache
from pathlib import Path

from cruzdiag import windows
from cruzdiag.crash import log
from cruzdiag.model import Context, Skipped

KEPT = 200_000  # Bytes of output. The answer is at the end, after the progress.
KILL_ON_CLOSE, EXTENDED_LIMITS = 0x2000, 9  # Values of a job object.
CONTINUOUS, SYSTEM_REQUIRED = 0x80000000, 0x1  # Values of SetThreadExecutionState.
AS_DATA, FROM_MODULE, NO_INSERTS = 0x22, 0x800, 0x200  # LoadLibraryEx and FormatMessage.

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateJobObjectW.restype = wintypes.HANDLE
_kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_kernel.SetInformationJobObject.argtypes = [
    *(wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
]
_kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel.SetThreadExecutionState.argtypes = [wintypes.DWORD]
_kernel.LoadLibraryExW.restype = wintypes.HMODULE
_kernel.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
_kernel.FreeLibrary.argtypes = [wintypes.HMODULE]
_kernel.FormatMessageW.argtypes = [
    *(wintypes.DWORD, wintypes.HMODULE, wintypes.DWORD, wintypes.DWORD),
    *(wintypes.LPWSTR, wintypes.DWORD, ctypes.c_void_p),
]


class _Limits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION. Only the flags are used."""

    _fields_ = [
        ("times", ctypes.c_int64 * 2),
        ("flags", wintypes.DWORD),
        ("sizes", ctypes.c_size_t * 2),
        ("processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD * 2),
        ("io", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


@contextlib.contextmanager
def _job() -> Iterator[int]:
    """A group of programs that ends with its handle, and so with CruzDiag."""
    job = _kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        limits = _Limits(flags=KILL_ON_CLOSE)
        if not _kernel.SetInformationJobObject(
            job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        yield job
    finally:
        _kernel.CloseHandle(job)


@contextlib.contextmanager
def awake() -> Iterator[None]:
    """Ask Windows not to sleep meanwhile. It changes no setting and ends with the thread."""
    _kernel.SetThreadExecutionState(CONTINUOUS | SYSTEM_REQUIRED)
    try:
        yield
    finally:
        _kernel.SetThreadExecutionState(CONTINUOUS)


def percent(output: bytes) -> float | None:
    """The last percentage that a tool wrote, from 0 to 1."""
    found = re.findall(rb"(\d{1,3})(?:[.,]\d+)?\s?%", output[-600:].replace(b"\0", b""))
    return int(found[-1]) / 100 if found and int(found[-1]) <= 100 else None


def decode(output: bytes) -> str:
    """``sfc`` writes in UTF-16 and the others in the encoding of the terminal."""
    if output.count(0) > len(output) // 4:
        return output.decode("utf-16-le", "replace")
    return output.decode("oem", "replace")


def follow(
    context: Context, command: list[str], timeout: float, part: tuple[float, float] = (0, 1)
) -> tuple[int, str]:
    """Code and output of a read-only tool. ``part`` is the piece of the check that it takes."""
    if context.cancel.is_set() or timeout <= 0:
        raise Skipped("too_long")
    # The log gets the program name and its code, never the arguments or the output.
    name, end, output = Path(command[0]).name, time.monotonic() + timeout, bytearray()

    def collect(pipe: int) -> None:
        with contextlib.suppress(OSError):
            while piece := os.read(pipe, 65536):
                output.extend(piece)
                if len(output) > 2 * KEPT:
                    del output[: len(output) - KEPT & ~1]  # Even: UTF-16 has pairs of bytes.

    try:
        with awake(), _job() as job:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if not _kernel.AssignProcessToJobObject(job, int(process._handle)):
                # Without the group it could go on alone, so it does not go on at all.
                process.kill()
                raise ctypes.WinError(ctypes.get_last_error())
            reader = threading.Thread(target=collect, args=(process.stdout.fileno(),), daemon=True)
            reader.start()
            while process.poll() is None:
                if context.cancel.wait(0.1) or time.monotonic() > end:
                    if not context.cancel.is_set():
                        log.warning("command %s stopped after %s s", name, round(timeout))
                    raise Skipped("too_long")
                done = percent(bytes(output[-600:]))
                if done is not None:
                    context.tell(part[0] + done * (part[1] - part[0]))
            reader.join(5)
    except OSError as error:
        log.warning("command %s did not run: %s", name, type(error).__name__)
        raise Skipped("windows_no_answer") from error
    context.tell(part[1])
    log.info("command %s ended with code %s", name, process.returncode)
    return process.returncode, decode(bytes(output))


def squeeze(text: str) -> str:
    """Without spaces or line breaks, which change with the width of the terminal."""
    return "".join(text.split()).casefold()


@cache
def message(module: str, number: int) -> str:
    """First line of a message of Windows, in the language of this PC. Empty if there is none.

    The number is the same in every language, so an answer is understood in all of them.
    """
    handle = _kernel.LoadLibraryExW(str(windows.SYSTEM / module), None, AS_DATA)
    if not handle:
        return ""
    try:
        text = ctypes.create_unicode_buffer(4000)
        _kernel.FormatMessageW(FROM_MODULE | NO_INSERTS, handle, number, 0, text, len(text), None)
    finally:
        _kernel.FreeLibrary(handle)
    return squeeze(next(iter(text.value.strip().splitlines()), ""))


def says(output: str, module: str, number: int) -> bool:
    text = message(module, number)
    return bool(text) and text in squeeze(output)
