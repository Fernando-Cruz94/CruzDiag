"""Asks Windows for data with PowerShell. It only reads."""

import ctypes
import json
import winreg
from collections.abc import Callable
from pathlib import Path

from cruzdiag.crash import log
from cruzdiag.model import Context, Skipped


def _home() -> Path:
    """The folder of Windows. It asks Windows, because a variable could have been changed."""
    text = ctypes.create_unicode_buffer(260)
    if not ctypes.windll.kernel32.GetSystemWindowsDirectoryW(text, len(text)):
        raise ctypes.WinError()
    return Path(text.value)


# Every program of Windows is opened with its whole path. With only its name, Windows would first
# look next to CruzDiag, where another program could have the same name.
HOME = _home()
SYSTEM = HOME / "System32"
# End of a query whose answer may have names. PowerShell writes other letters in the encoding
# of each PC, so they go as JSON escapes.
TO_JSON = r""" |
  ConvertTo-Json -Depth 3 -Compress |
  ForEach-Object { [regex]::Replace($_, '[^ -~]', { '\u{0:x4}' -f [int]$args[0].Value[0] }) }
"""


# An old laptop with a mechanical disk can take many seconds only to open PowerShell.
PATIENCE = 45
LIMIT = PATIENCE + 5  # Of a check that asks once.
# Modules come only from Windows. By default PowerShell looks first in the documents of the user,
# where another program could leave one with the same name, also for an administrator.
ONLY_WINDOWS = r"$env:PSModulePath = $PSHOME + '\Modules'; "


def library(name: str) -> ctypes.WinDLL:
    """A library of Windows by its whole path, never one next to CruzDiag."""
    return ctypes.WinDLL(str(SYSTEM / name))


def read(
    context: Context,
    name: str,
    query: str,
    summarize: Callable[[dict], dict],
    timeout: float = PATIENCE,
) -> dict:
    """Answer of ``query``. Windows is asked once per scan and ``name``, even if it fails."""
    if name not in context.facts:
        try:
            context.facts[name] = _ask(context, name, query, summarize, timeout)
        except Skipped as skipped:
            context.facts[name] = Skipped(skipped.reason)
    answer = context.facts[name]
    if isinstance(answer, Skipped):
        raise Skipped(answer.reason) from answer
    return answer


def _ask(
    context: Context,
    name: str,
    query: str,
    summarize: Callable[[dict], dict],
    timeout: float,
) -> dict:
    powershell = SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    output = context.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", ONLY_WINDOWS + query],
        timeout=timeout,
    )
    try:
        raw = json.loads(output)
        if not isinstance(raw, dict):
            raise TypeError("Expected a JSON object")
        return summarize(raw)
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as error:
        # Only the kind of error: the answer may have names.
        log.warning("answer about %s not understood: %s", name, type(error).__name__)
        raise Skipped("windows_no_answer") from error


def period(query: str, days: int) -> str:
    """``query`` for the last ``days`` days. A log is asked in milliseconds."""
    return query.replace("MILLISECONDS", str(days * 24 * 60 * 60 * 1000))


def reviewed(raw: dict, days: int) -> int:
    """Days that the log really has, because it may be newer than the period asked for."""
    if type(raw["days"]) not in (int, float) or raw["days"] < 0:
        raise ValueError("Invalid event period")
    return max(1, min(days, int(raw["days"])))


def rows(raw: dict, key: str) -> list[dict]:
    """Reject invalid collections, including empty strings or objects that look empty."""
    items = raw[key]
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise TypeError("Expected a list of objects")
    return items


def known(facts: dict, name: str, key: str) -> list:
    """List inside an answer that a scan already has. Empty if Windows did not give it."""
    answer = facts.get(name)
    return [] if answer is None or isinstance(answer, Skipped) else answer[key]


def exists(root: int, path: str) -> bool:
    """Whether a registry key is there."""
    try:
        winreg.CloseKey(winreg.OpenKey(root, path))
    except FileNotFoundError:
        return False
    except OSError as error:
        raise Skipped("windows_no_answer") from error
    return True


def values(root: int, path: str) -> dict:
    """Names and values of a registry key. Empty if it does not exist."""
    return dict(_list(root, path, lambda key, n: winreg.EnumValue(key, n)[:2]))


def keys(root: int, path: str) -> list[str]:
    """Names of the keys inside a registry key. Empty if it does not exist."""
    return _list(root, path, winreg.EnumKey)


def _list(root: int, path: str, item: Callable) -> list:
    found = []
    try:
        with winreg.OpenKey(root, path) as key:
            while True:
                try:
                    found.append(item(key, len(found)))
                except OSError as error:
                    if getattr(error, "winerror", None) == 259:  # ERROR_NO_MORE_ITEMS
                        return found
                    raise
    except FileNotFoundError:
        return found
    except OSError as error:
        raise Skipped("windows_no_answer") from error
