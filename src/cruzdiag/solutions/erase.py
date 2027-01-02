"""Deletes files inside the folders of the closed list of ``places``. Nothing else deletes.

A program could swap a folder for a link while CruzDiag, maybe as administrator, is deleting. So
each folder is held open until its content is done: Windows does not let it, or any folder above
it, be moved or replaced meanwhile. It does let an empty folder become a link where it is, so
what is about to be deleted also says where it really is, once it is open. A link is never
followed, and a file that another program has open stays.
"""

import contextlib
import ctypes
import os
import time
from collections.abc import Iterator
from ctypes import byref, c_void_p, wintypes
from pathlib import Path

DEEPEST = 100  # Folders inside folders. No cache has so many.
DAY = 86400
# CreateFileW
LIST, READ_ATTRIBUTES, DELETE = 0x1, 0x80, 0x10000
NOBODY, READ_AND_WRITE = 0, 0x3  # What others may do meanwhile.
EXISTING, BACKUP, THE_LINK_ITSELF = 3, 0x02000000, 0x00200000
LINK, DIRECTORY = 0x400, 0x10  # Attributes.
DISPOSITION = 4  # SetFileInformationByHandle
EPOCH = 11_644_473_600  # Seconds from 1601, where Windows starts, to 1970.


class _Info(ctypes.Structure):
    """BY_HANDLE_FILE_INFORMATION"""

    _fields_ = [
        ("attributes", wintypes.DWORD),
        ("created", wintypes.FILETIME),
        ("accessed", wintypes.FILETIME),
        ("written", wintypes.FILETIME),
        *((name, wintypes.DWORD) for name in ("volume", "high", "low", "links", "id1", "id2")),
    ]


_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateFileW.restype = wintypes.HANDLE
_kernel.CreateFileW.argtypes = (
    *(wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, c_void_p),
    *(wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE),
)
_kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
_kernel.GetFileInformationByHandle.argtypes = (wintypes.HANDLE, c_void_p)
_kernel.SetFileInformationByHandle.argtypes = (
    *(wintypes.HANDLE, ctypes.c_int, c_void_p, wintypes.DWORD),
)
_kernel.GetFinalPathNameByHandleW.argtypes = (
    *(wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD),
)


@contextlib.contextmanager
def _open(path: str, access: int, share: int) -> Iterator[int]:
    """Raises OSError, also if another program is using it."""
    options = BACKUP | THE_LINK_ITSELF
    handle = _kernel.CreateFileW(_long(path), access, share, None, EXISTING, options, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield handle
    finally:
        _kernel.CloseHandle(handle)


def _long(path: str) -> str:
    return path if path.startswith("\\\\?\\") else f"\\\\?\\{path}"


def _info(handle: int) -> _Info:
    info = _Info()
    if not _kernel.GetFileInformationByHandle(handle, byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info


@contextlib.contextmanager
def _held(path: str) -> Iterator[int]:
    """A folder that nobody can move while it is open. Raises OSError if it is a link."""
    with _open(path, LIST | READ_ATTRIBUTES, READ_AND_WRITE) as handle:
        attributes = _info(handle).attributes
        if attributes & LINK or not attributes & DIRECTORY:
            raise OSError("Not a folder")
        yield handle


@contextlib.contextmanager
def _place(folder: Path) -> Iterator[None]:
    """The folder of the list. Raises OSError if a link in its path leads somewhere else."""
    with _held(str(folder)) as handle:
        if not _is_at(handle, str(folder)):
            raise OSError("It leads to another folder")
        yield


def _is_at(handle: int, path: str) -> bool:
    """Whether what was opened is there, and not where a link of its path leads."""
    real = ctypes.create_unicode_buffer(32768)
    if not _kernel.GetFinalPathNameByHandleW(handle, real, len(real), 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return os.path.normcase(real.value) == os.path.normcase(_long(path))


def _seconds(moment: wintypes.FILETIME) -> float:
    return (moment.dwHighDateTime << 32 | moment.dwLowDateTime) / 1e7 - EPOCH


def _entries(folder: str) -> list[os.DirEntry]:
    with contextlib.suppress(OSError), os.scandir(folder) as found:
        return list(found)
    return []


def _is_link(entry: os.DirEntry) -> bool:
    attributes = entry.stat(follow_symlinks=False).st_file_attributes
    return bool(attributes & LINK)


def _old(entry: os.DirEntry, before: float) -> bool:
    """Both dates count: a file that was unpacked today may say that it was written in 2010."""
    found = entry.stat(follow_symlinks=False)
    return max(found.st_birthtime, found.st_mtime) < before


def _tree(entry: os.DirEntry, before: float, deep: int = 0) -> tuple[int, bool]:
    """Bytes of the files that could go, and whether that is all there is inside."""
    try:
        if _is_link(entry) or deep > DEEPEST:
            return 0, False
        if not entry.is_dir(follow_symlinks=False):
            old = _old(entry, before)
            return (entry.stat(follow_symlinks=False).st_size if old else 0), old
        with os.scandir(entry.path) as found:
            inside = [_tree(item, before, deep + 1) for item in found]
        whole = _old(entry, before)  # A program may be about to use an empty one.
    except OSError:  # Windows does not let it be seen.
        return 0, False
    return sum(size for size, _ in inside), whole and all(every for _, every in inside)


def measure(folder: Path, days: int = 0, whole: bool = False) -> int:
    """Bytes that ``erase`` would try to delete. It changes nothing.

    With ``days``, only what nobody wrote since then. With ``whole``, a folder inside this one
    goes complete or not at all: half of it could break the program that left it there.
    """
    try:
        with _place(folder):
            found = [_tree(entry, _limit(days)) for entry in _entries(str(folder))]
    except OSError:
        return 0
    return sum(size for size, complete in found if complete or not whole)


def _limit(days: int) -> float:
    return time.time() - days * DAY if days else float("inf")


def erase(folder: Path, days: int = 0, whole: bool = False) -> None:
    """Delete what is inside a folder, and never the folder itself. What cannot go stays."""
    before = _limit(days)
    with contextlib.suppress(OSError), _place(folder):
        for entry in _entries(str(folder)):
            if not whole or (_tree(entry, before)[1] and _free(entry)):
                _delete(entry, before)


def _free(entry: os.DirEntry) -> bool:
    """Whether no program has any file of it open."""
    try:
        if entry.is_dir(follow_symlinks=False):
            return all(map(_free, _entries(entry.path)))
        with _open(entry.path, DELETE | READ_ATTRIBUTES, NOBODY):
            return True
    except OSError:
        return False


def _delete(entry: os.DirEntry, before: float, deep: int = 0) -> None:
    with contextlib.suppress(OSError):
        if _is_link(entry) or deep > DEEPEST:
            return
        if not entry.is_dir(follow_symlinks=False):
            _delete_file(entry.path, before)
            return
        with _held(entry.path):
            for item in _entries(entry.path):
                _delete(item, before, deep + 1)
        if _old(entry, before):  # As it was listed, before emptying it.
            _delete_folder(entry.path)


def _delete_file(path: str, before: float) -> None:
    """Look at the open file itself, because the one that was listed may be another by now."""
    with _open(path, DELETE | READ_ATTRIBUTES, NOBODY) as handle:
        info = _info(handle)
        if info.attributes & (LINK | DIRECTORY) or not _is_at(handle, path):
            return
        if max(_seconds(info.created), _seconds(info.written)) < before:
            _dispose(handle)


def _delete_folder(path: str) -> None:
    """Windows refuses it if something is left inside. A file may have taken its name by now."""
    with _open(path, DELETE | READ_ATTRIBUTES, READ_AND_WRITE) as handle:
        kind = _info(handle).attributes & (LINK | DIRECTORY)
        if kind == DIRECTORY and _is_at(handle, path):
            _dispose(handle)


def _dispose(handle: int) -> None:
    """Delete exactly what is open, whatever its path leads to by now."""
    yes = wintypes.BOOL(True)
    _kernel.SetFileInformationByHandle(handle, DISPOSITION, byref(yes), ctypes.sizeof(yes))
