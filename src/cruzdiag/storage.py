"""Write files so that a failure never leaves half a file. Each one goes through a temporary.

A failure is written in the log with the name of the file, never its folder, which has the name
of the user.
"""

import contextlib
import logging
import os
from collections.abc import Iterator
from pathlib import Path

log = logging.getLogger("cruzdiag")  # The same one as in ``crash``, which uses this module.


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


def replace(path: Path, text: str) -> None:
    """Write ``path``, or replace it if it exists."""
    # With its own number, two open programs never write the same temporary.
    temporary = path.with_name(f".{path.stem}-{os.getpid()}.tmp")
    with _noted(path.name):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            temporary.write_text(text, encoding="utf-8")
            os.replace(temporary, path)
        except OSError:
            with contextlib.suppress(OSError):  # The first error is the one that matters.
                temporary.unlink(missing_ok=True)
            raise


def save_new(text: str, folder: Path, stem: str, suffix: str) -> Path:
    """Write under a new name: an earlier file is never overwritten."""
    with _noted(f"{stem}{suffix}"):
        return _save_new(text, folder, stem, suffix)


def _save_new(text: str, folder: Path, stem: str, suffix: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f".{stem}-{os.getpid()}.tmp"
    try:
        temporary.write_text(text, encoding="utf-8")
        number = 1
        while True:
            path = folder / (f"{stem}{suffix}" if number == 1 else f"{stem}-{number}{suffix}")
            try:
                temporary.rename(path)  # On Windows this never replaces an existing file.
                return path
            except FileExistsError:
                number += 1
    finally:
        temporary.unlink(missing_ok=True)
