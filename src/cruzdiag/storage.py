"""Write files so that a failure never leaves half a file. Each one goes through a temporary.

A failure is written in the log with the name of the file, never its folder, which has the name
of the user.
"""

import _winapi
import contextlib
import ctypes
import hashlib
import logging
import os
import time
from collections.abc import Iterator
from pathlib import Path

log = logging.getLogger("cruzdiag")  # The same one as in ``crash``, which uses this module.


LOCK_WAIT_MS = 5_000


class Busy(OSError):
    """Another CruzDiag has the mutex and did not free it in time."""

    def __init__(self) -> None:  # ERROR_TIMEOUT, in the user's language.
        super().__init__(0, ctypes.FormatError(1460).strip(), None, 1460)


def locked(path: Path, group: str) -> contextlib.AbstractContextManager[None]:
    """Share one Windows mutex per file, including across processes."""
    key = hashlib.sha256(os.fsencode(os.path.normcase(path.absolute()))).hexdigest()
    return mutex(f"{group}-{key}")


@contextlib.contextmanager
def mutex(name: str) -> Iterator[None]:
    """One for the whole PC, whoever the user is. Raises Busy."""
    try:
        handle = _winapi.CreateMutexW(0, False, rf"Global\CruzDiag-{name}")
    except PermissionError as error:  # The CruzDiag of another user has it open.
        raise Busy from error
    try:
        # An abandoned mutex also gives us ownership. Replacement is atomic.
        if _winapi.WaitForSingleObject(handle, LOCK_WAIT_MS) == _winapi.WAIT_TIMEOUT:
            raise Busy
        try:
            yield
        finally:
            _winapi.ReleaseMutex(handle)
    finally:
        _winapi.CloseHandle(handle)


def kind(error: Exception) -> str:
    """Type and number of an error. Its message may have a path."""
    return f"{type(error).__name__} {getattr(error, 'errno', None) or ''}".strip()


@contextlib.contextmanager
def _noted(name: str) -> Iterator[None]:
    try:
        yield
    except OSError as error:
        log.warning("%s not written: %s", name, kind(error))
        raise


@contextlib.contextmanager
def _temporary(folder: Path, text: str) -> Iterator[Path]:
    """Reserve a separate file for each writer, on the destination volume."""
    folder.mkdir(parents=True, exist_ok=True)
    # Not ``tempfile``: on Windows it retries almost forever if the folder denies writing.
    temporary = folder / f".cruzdiag-{os.urandom(8).hex()}.tmp"
    try:
        temporary.write_text(text, encoding="utf-8")
        yield temporary
    finally:
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)


def replace(path: Path, text: str) -> None:
    """Write atomically. A reader may briefly hold the destination open on Windows."""
    with _noted(path.name), _temporary(path.parent, text) as temporary:
        for attempt in range(3):
            try:
                os.replace(temporary, path)
                return
            except PermissionError as error:
                if getattr(error, "winerror", None) != 32 or attempt == 2:
                    raise
                time.sleep(0.05)


def save_new(text: str, folder: Path, stem: str, suffix: str, logged: str = "") -> Path:
    """Write under a new name: an earlier file is never overwritten.

    ``logged`` replaces the name in the log, for the files named after a person.
    """
    with _noted(logged or f"{stem}{suffix}"), _temporary(folder, text) as temporary:
        number = 1
        while True:
            path = folder / (f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}")
            try:
                temporary.rename(path)  # On Windows this never replaces an existing file.
                return path
            except FileExistsError:
                number += 1
