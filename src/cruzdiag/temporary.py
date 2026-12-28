"""Space used by temporary files. It only adds up sizes: no file is opened or deleted."""

import contextlib
import os
import time

from cruzdiag.model import GB, MB, Check, Context, Skipped, Step

SECONDS = 20  # Longest count. What was added up until then is still true.


def folders() -> list[str]:
    """The temporary folders of this user and of Windows."""
    windows = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "Temp")
    found = (os.environ.get("TEMP", ""), windows)
    return list({os.path.normcase(os.path.normpath(path)): path for path in found if path}.values())


def add_up(context: Context, pending: list[str], end: float) -> int | None:
    """Bytes inside some folders, until ``end``. None if Windows did not let any be read."""
    pending, total, read = list(pending), 0, False
    while pending and time.monotonic() < end and not context.cancel.is_set():
        try:
            with os.scandir(pending.pop()) as entries:
                read = True
                for index, entry in enumerate(entries):
                    if index % 128 == 127 and (context.cancel.is_set() or time.monotonic() >= end):
                        pending.clear()
                        break
                    with contextlib.suppress(OSError):  # Deleted meanwhile.
                        # A link could lead to personal folders or go round in circles.
                        if entry.is_symlink() or entry.is_junction():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(entry.path)
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
        except OSError:  # Windows does not allow it.
            continue
    return total if read else None


def check_temporary(context: Context) -> Check:
    """Only informs. "At least", because Windows hides some folders without administrator."""
    total = add_up(context, folders(), time.monotonic() + SECONDS)
    if total is None:
        raise Skipped("windows_no_answer")
    if total < GB:
        return Check("temporary", "temporary_mb", "ok", {"n": total // MB})
    return Check("temporary", "temporary_gb", "ok", {"n": total // GB})


STEP = Step("temporary", check_temporary, seconds=2, limit=SECONDS + 10, cost="medium")
