"""Administrator permission, only when the person accepts it.

Nothing here changes the PC. Windows itself asks before it opens a program as administrator.
"""

import ctypes
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from cruzdiag.crash import log

RESET = "PYINSTALLER_RESET_ENVIRONMENT"  # The new .exe must not reuse the files of this one.
SHOW, FIRST_GOOD = 1, 33  # ShellExecute answers 32 or less when it could not open it.


def is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def command(code: str, options: Sequence[str] = ()) -> tuple[str, str]:
    """Program and arguments that open this window again.

    Without the .exe there is no program to open again, so Python runs ``code``. The options are
    always words of CruzDiag itself, never what someone wrote.
    """
    if any(not re.fullmatch(r"[a-z_-]+", option) for option in options):
        raise ValueError("Invalid option")
    arguments = " ".join(options)
    if getattr(sys, "frozen", False):
        return sys.executable, arguments
    program = Path(sys.executable).with_name("pythonw.exe")
    return str(program), f'-c "{code}" {arguments}'.strip()


def open_again(code: str, options: Sequence[str] = ()) -> bool:
    """Open another window as administrator. False if the person or Windows said no."""
    program, arguments = command(code, options)
    execute = ctypes.windll.shell32.ShellExecuteW
    execute.restype = ctypes.c_void_p
    previous = os.environ.get(RESET)
    os.environ[RESET] = "1"
    try:
        answer = execute(None, "runas", program, arguments, None, SHOW) or 0
    finally:
        if previous is None:
            os.environ.pop(RESET, None)
        else:
            os.environ[RESET] = previous
    log.info("open as administrator: %s", answer if answer < FIRST_GOOD else "done")
    return answer >= FIRST_GOOD
