"""Whether Windows is waiting for a restart to finish an update. It only reads the registry."""

import winreg

from cruzdiag import windows
from cruzdiag.model import Check, Context, Step

VERSION = r"SOFTWARE\Microsoft\Windows\CurrentVersion"
# These keys only exist while a restart is pending. The list of files to rename at the next start
# is not used: many programs fill it, so it is there on PCs where nothing is pending.
KEYS = (
    rf"{VERSION}\Component Based Servicing\RebootPending",
    rf"{VERSION}\WindowsUpdate\Auto Update\RebootRequired",
)


def check_restart(context: Context) -> Check:
    if any(windows.exists(winreg.HKEY_LOCAL_MACHINE, path) for path in KEYS):
        return Check("pending_restart", "restart_pending", "warning")
    return Check("pending_restart", "restart_none", "ok")


STEP = Step("pending_restart", check_restart, seconds=0.1, limit=10)
