"""Checks of the Deep mode. Technician only: the client edition does not include this module.

They take long because they read everything: the files of Windows, the file system and the disks.
Nothing is repaired. ``sfc``, ``DISM`` and ``chkdsk`` only run with the options that check.
"""

import ctypes
import mmap
import re
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import dataclass, replace

from cruzdiag import admin, disk, health, network, runner, windows
from cruzdiag.model import GB, PUBLIC_IPS, Check, Context, Skipped, Step

MINUTE = 60
TOOL_LIMIT = 45 * MINUTE  # A slow PC with a mechanical disk can need it.

# Messages of sfc.exe and of ulib.dll (chkdsk). The first one of a list that appears wins, because
# "no violations, but the metadata is damaged" begins like "no violations".
SFC = "sfc.exe"
SFC_ANSWERS = (
    (1073745941, "files_unsure"),
    (1073745931, "files_damaged"),
    (1073745930, "files_fine"),
)
SFC_WAITS = {1073745933: "restart_first", 1073745939: "windows_busy"}
CHKDSK_FINE, CHKDSK_DAMAGED = 1125, (1127, 1128, 1141)
# DISM can always write in English.
STORE_ANSWERS = {
    "no component store corruption detected": ("store_fine", "ok"),
    "the component store is repairable": ("store_repairable", "warning"),
    "the component store cannot be repaired": ("store_broken", "critical"),
}
CHECKED_SYSTEMS = ("NTFS", "FAT32", "FAT", "exFAT")  # chkdsk has nothing to do in the others.


def _need_admin() -> None:
    if not admin.is_admin():
        raise Skipped("needs_admin")


# Files of Windows


def _store(context: Context, option: str, end: float, part: tuple[float, float]) -> Check:
    command = [str(windows.SYSTEM / "Dism.exe"), "/Online", "/English", "/Cleanup-Image", option]
    _, output = runner.follow(context, command, end - time.monotonic(), part)
    text = " ".join(output.casefold().split())
    for answer, (data, status) in STORE_ANSWERS.items():
        if answer in text:
            return Check("component_store", data, status)
    raise Skipped("windows_no_answer")


def check_component_store(context: Context) -> Check:
    """The copies that Windows keeps to repair itself. Known damage needs no long search."""
    _need_admin()
    end = time.monotonic() + TOOL_LIMIT
    known = _store(context, "/CheckHealth", end, (0, 0.02))
    return known if known.status != "ok" else _store(context, "/ScanHealth", end, (0.02, 1))


def check_system_files(context: Context) -> Check:
    _need_admin()
    command = [str(windows.SYSTEM / SFC), "/verifyonly"]
    _, output = runner.follow(context, command, TOOL_LIMIT)
    for number, data in SFC_ANSWERS:
        if runner.says(output, SFC, number):
            return Check("system_files", data, "ok" if data == "files_fine" else "warning")
    for number, reason in SFC_WAITS.items():
        if runner.says(output, SFC, number):
            raise Skipped(reason)
    raise Skipped("windows_no_answer")


# File system


def file_system(letter: str) -> str:
    """NTFS, FAT32... or empty if Windows does not say it."""
    name = ctypes.create_unicode_buffer(64)
    ctypes.windll.kernel32.GetVolumeInformationW(
        f"{letter}:\\", None, 0, None, None, None, name, len(name)
    )
    return name.value


def _volume_is_fine(context: Context, letter: str, end: float, part: tuple) -> bool | None:
    """None if chkdsk could not say it. It never gets an option, only the drive."""
    try:
        code, output = runner.follow(
            context,
            [str(windows.SYSTEM / "chkdsk.exe"), f"{letter}:"],
            end - time.monotonic(),
            part,
        )
    except Skipped:
        if context.cancel.is_set():
            raise
        return None
    if any(runner.says(output, "ulib.dll", number) for number in CHKDSK_DAMAGED):
        return False
    # Code 3 is both "it has errors" and "it could not be checked", so alone it says nothing.
    return True if code == 0 or runner.says(output, "ulib.dll", CHKDSK_FINE) else None


def check_file_system(context: Context) -> Check:
    """One result for all the internal drives."""
    _need_admin()
    found = disk.read_disks(context)
    letters = [drive.letter for drive in (found["windows"], *found["others"]) if drive]
    letters = [letter for letter in letters if file_system(letter) in CHECKED_SYSTEMS]
    if not letters:
        raise Skipped("windows_no_answer")
    end, total, answers = time.monotonic() + TOOL_LIMIT, len(letters), {}
    for n, letter in enumerate(letters):
        answers[letter] = _volume_is_fine(context, letter, end, (n / total, (n + 1) / total))
    damaged = [letter for letter, fine in answers.items() if fine is False]
    if damaged:
        values = {"n": len(damaged), "total": total, "drive": damaged[0]}
        return Check("file_system", "volumes_damaged", "warning", values)
    fine = sum(answer is True for answer in answers.values())
    if not fine:
        raise Skipped("windows_no_answer")
    if fine < total:
        return Check("file_system", "volumes_partial", "skipped", {"n": fine, "total": total})
    return Check("file_system", "volumes_fine", "ok", {"n": total})


# Reading of the disks

READ_LIMIT = 30 * MINUTE  # For all the disks. A large mechanical one is not read whole.
BLOCK = 8 * 1024**2
RUN = 8  # Blocks in a row, so a mechanical disk does not spend its time moving.
ORDER = (0, 4, 2, 6, 1, 5, 3, 7)  # If the time runs out, what was read is spread evenly.
ENOUGH = 5  # Bad areas. To go on would only strain a disk that is failing.
SECTOR = 4096
# CRC, sector not found, hardware error of the device and input or output error.
BAD_AREA = {23, 27, 483, 1117}
GENERIC_READ, SHARE_ALL, OPEN_EXISTING, NO_BUFFERING = 0x80000000, 7, 3, 0x20000000
INVALID = ctypes.c_void_p(-1).value
DISKS = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$d = Get-CimInstance -Namespace root/Microsoft/Windows/Storage MSFT_Disk |
  Select-Object Number, BusType, Size, IsOffline
@{ disks = @($d) } | ConvertTo-Json -Depth 3 -Compress
"""

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateFileW.restype = wintypes.HANDLE
_kernel.CreateFileW.argtypes = [
    *(wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p),
    *(wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE),
]
_kernel.SetFilePointerEx.argtypes = [
    *(wintypes.HANDLE, ctypes.c_int64, ctypes.c_void_p, wintypes.DWORD)
]
_kernel.ReadFile.argtypes = [
    *(wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD),
    *(ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p),
]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]


@dataclass
class Reading:
    """What was read of one disk."""

    size: int
    done: int = 0  # Bytes that were tried.
    bad: int = 0  # Blocks with something that cannot be read.


class Source:
    """A disk opened only to read. What it says goes over the same memory and is never looked at."""

    def __init__(self, path: str) -> None:
        self._handle = _kernel.CreateFileW(
            path, GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, NO_BUFFERING, None
        )
        if self._handle == INVALID:
            raise ctypes.WinError(ctypes.get_last_error())
        self._memory = mmap.mmap(-1, BLOCK)  # Aligned, as Windows asks for.
        self._place = (ctypes.c_char * BLOCK).from_buffer(self._memory)

    def __enter__(self) -> "Source":
        return self

    def __exit__(self, *error: object) -> None:
        _kernel.CloseHandle(self._handle)
        del self._place
        self._memory.close()

    def read(self, start: int, size: int) -> int:
        """0, or the number of the error of Windows."""
        count = wintypes.DWORD()
        if _kernel.SetFilePointerEx(self._handle, start, None, 0) and _kernel.ReadFile(
            self._handle, self._place, size, ctypes.byref(count), None
        ):
            return 0
        return ctypes.get_last_error()


def blocks(size: int) -> Iterator[tuple[int, int]]:
    """Start and size of every block of a disk, each one once, in eight rounds."""
    size -= size % SECTOR
    run = RUN * BLOCK
    for first in ORDER:
        for place in range(first * run, size, len(ORDER) * run):
            for start in range(place, min(place + run, size), BLOCK):
                yield start, min(BLOCK, size - start)


def read_disk(context: Context, path: str, size: int, limit: float, part: tuple) -> Reading:
    """Read until the end, until ``limit`` seconds or until there are enough bad areas."""
    found, begin = Reading(size), time.monotonic()
    with Source(path) as source:
        for start, length in blocks(size):
            spent = time.monotonic() - begin
            if context.cancel.is_set():
                raise Skipped("too_long")
            if spent > limit or found.bad >= ENOUGH:
                break
            error = source.read(start, length)
            if error in BAD_AREA:  # Once more, because a single failure may be of the moment.
                error = source.read(start, length)
            if error and error not in BAD_AREA:
                raise ctypes.WinError(error)
            found.bad += bool(error)
            found.done += length
            done = max(found.done / size, spent / limit)
            context.tell(part[0] + done * (part[1] - part[0]))
        else:
            found.done = size  # Also the last bytes, less than a sector.
    return found


def internal_disks(raw: dict) -> dict:
    """Number and size of each internal disk."""
    found = {}
    for row in windows.rows(raw, "disks"):
        number, size = row["Number"], row["Size"]
        if any(type(n) is not int or n < 0 for n in (number, size, row["BusType"])):
            raise ValueError("Invalid disk")
        if size and not row["IsOffline"] and row["BusType"] not in disk.NOT_INTERNAL:
            found[number] = size
    return {"sizes": found}


def _is_failing(context: Context) -> bool:
    try:
        return windows.read(context, "health", health.QUERY, health.summarize)["failing"] > 0
    except Skipped:
        return False


def check_disk_read(context: Context) -> Check:
    """One result for all the internal disks: the one with the most areas that cannot be read."""
    _need_admin()
    if _is_failing(context):  # Its data must be copied before anything else.
        raise Skipped("disk_at_risk")
    sizes = windows.read(context, "internal_disks", DISKS, internal_disks)["sizes"]
    if not sizes:
        raise Skipped("windows_no_answer")
    found, end, total = {}, time.monotonic() + READ_LIMIT, len(sizes)
    with runner.awake():
        for n, (number, size) in enumerate(sizes.items()):
            limit = (end - time.monotonic()) / (total - n)
            try:
                path, part = rf"\\.\PhysicalDrive{number}", (n / total, (n + 1) / total)
                found[number] = read_disk(context, path, size, limit, part)
            except OSError as error:
                runner.log.warning("disk not read: error %s", error.winerror)
    if not found:
        raise Skipped("windows_no_answer")
    done, whole = sum(r.done for r in found.values()), sum(sizes.values())
    values = {"percent": done * 100 // whole, "size": whole // GB}
    worst = max(found, key=lambda number: found[number].bad)
    if bad := found[worst].bad:
        return Check("disk_read", "areas_bad", "critical", values | {"n": bad, "disk": worst})
    if len(found) < total:
        return Check(
            "disk_read", "disks_partial", "skipped", {"n": len(found), "total": total, **values}
        )
    return Check("disk_read", "areas_fine", "ok", values)


# Stability of the connection

TESTS = 60  # One per second, to the router and to the internet at the same time.
LOST, SLOW, VARIES = 5, 150, 30  # Percent lost, and milliseconds.


@dataclass(frozen=True)
class Line:
    lost: int
    average: int
    jitter: int  # How much the time changes from one answer to the next.

    @property
    def unstable(self) -> bool:
        return self.lost * 100 >= LOST * TESTS or self.average >= SLOW or self.jitter >= VARIES


def measure(output: str) -> Line | None:
    """None if nobody answers. Only a real reply has "TTL=", in every Windows language."""
    replies = [line for line in output.splitlines() if re.search(r"\bTTL=\d+", line, re.I)]
    times = [int(t[1]) for line in replies if (t := re.search(r"[=<]\s*(\d+)\s*ms", line, re.I))]
    if not times:
        return None
    changes = [abs(a - b) for a, b in zip(times, times[1:], strict=False)]
    return Line(
        max(0, TESTS - len(replies)),
        round(sum(times) / len(times)),
        round(sum(changes) / len(changes)) if changes else 0,
    )


def check_connection(context: Context) -> Check:
    """Many tests in a row tell apart a cut of the moment from a bad connection."""
    router, begin = network.read_network(context)["router"], time.monotonic()

    def test(address: str) -> Line | None:
        ping = [str(windows.SYSTEM / "ping.exe"), "-4", "-n", str(TESTS), "-w", "1000", address]
        return measure(context.run(ping, timeout=TESTS * 2.5))

    with ThreadPoolExecutor(2) as pool, runner.awake():
        internet = pool.submit(test, PUBLIC_IPS[0])
        near = pool.submit(test, router) if router else None
        while not internet.done() or (near and not near.done()):
            context.tell(min(0.99, (time.monotonic() - begin) / TESTS))
            time.sleep(0.1)
        far, close = internet.result(), near.result() if near else None
    if far is None:  # The checks before this one say if there is internet.
        raise Skipped("ping_no_answer")
    values = {"lost": far.lost, "n": far.average, "jitter": far.jitter, "total": TESTS}
    if close is None:  # Some routers work but ignore ping.
        data = "unstable_internet_only" if far.unstable else "steady_only"
        return Check("connection", data, "warning" if far.unstable else "ok", values)
    values |= {"router_lost": close.lost, "router_n": close.average, "router_jitter": close.jitter}
    if not far.unstable:  # Everything went through the router, so it only answers itself late.
        return Check("connection", "steady", "ok", values)
    data = "unstable_local" if close.unstable else "unstable_internet"
    return Check("connection", data, "warning", values)


def settle_replies(checks: list[Check]) -> None:
    """The long test has the last word over the four of the quick one, so one lost is no problem."""
    if checks[-1].status not in ("ok", "warning"):
        return
    for n, check in enumerate(checks):
        lost_some = check.data == "replies" and check.values["n"]
        if check.name in ("router", "internet_ip") and lost_some and check.status == "warning":
            checks[n] = replace(check, status="ok")


# From the shortest to the longest, so that a cancelled scan keeps as much as possible.
STEPS = (
    Step(
        *("connection", check_connection, TESTS + 1, TESTS * 3),
        after=settle_replies,
        cost="slow",
        mode="deep",
    ),
    *(
        Step(name, run, seconds, limit, cost="slow", level="advanced", mode="deep")
        for name, run, seconds, limit in (
            ("file_system", check_file_system, 90, TOOL_LIMIT + MINUTE),
            ("component_store", check_component_store, 180, TOOL_LIMIT + MINUTE),
            ("system_files", check_system_files, 240, TOOL_LIMIT + MINUTE),
            ("disk_read", check_disk_read, 900, READ_LIMIT + 2 * MINUTE),
        )
    ),
)
