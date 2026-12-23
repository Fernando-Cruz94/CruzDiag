"""Administrator permission. Technician only: the client edition does not include this module.

Nothing here changes the PC. Windows itself asks before it opens a program as administrator.
"""

import ctypes
import os
import sys
from pathlib import Path

from cruzdiag.crash import log

# Without the .exe there is no program to open again, so Python opens the window.
WINDOW = (
    "from cruzdiag import crash, settings, tech; crash.start_log(crash.default_folder()); "
    "tech.open_window(settings.default_path())"
)
RESET = "PYINSTALLER_RESET_ENVIRONMENT"  # The new .exe must not reuse the files of this one.
SHOW, FIRST_GOOD = 1, 33  # ShellExecute answers 32 or less when it could not open it.


def is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def command() -> tuple[str, str]:
    """Program and arguments that open this window again."""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    return str(Path(sys.executable).with_name("pythonw.exe")), f'-c "{WINDOW}"'


def open_again() -> bool:
    """Open another window as administrator. False if the person or Windows said no."""
    program, arguments = command()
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
