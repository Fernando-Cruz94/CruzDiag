"""Write files so that a failure never leaves half a file. Each one goes through a temporary."""

import os
from pathlib import Path


def replace(path: Path, text: str) -> None:
    """Write ``path``, or replace it if it exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def save_new(text: str, folder: Path, stem: str, suffix: str) -> Path:
    """Write under a new name: an earlier file is never overwritten."""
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
