"""Asks Windows for data with PowerShell. It only reads."""

import json
import os
import winreg
from collections.abc import Callable
from pathlib import Path

from cruzdiag.crash import log
from cruzdiag.model import Context, Skipped

SYSTEM = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
# End of a query whose answer may have names. PowerShell writes other letters in the encoding
# of each PC, so they go as JSON escapes.
TO_JSON = r""" |
  ConvertTo-Json -Depth 3 -Compress |
  ForEach-Object { [regex]::Replace($_, '[^ -~]', { '\u{0:x4}' -f [int]$args[0].Value[0] }) }
"""


def read(context: Context, name: str, query: str, summarize: Callable[[dict], dict]) -> dict:
    """Answer of ``query``. Windows is asked once per scan and ``name``, even if it fails."""
    if name not in context.facts:
        try:
            context.facts[name] = _ask(context, name, query, summarize)
        except Skipped as skipped:
            context.facts[name] = skipped
    answer = context.facts[name]
    if isinstance(answer, Skipped):
        raise Skipped(answer.reason) from answer
    return answer


def _ask(context: Context, name: str, query: str, summarize: Callable[[dict], dict]) -> dict:
    powershell = SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    output = context.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", query], timeout=20
    )
    try:
        return summarize(json.loads(output))
    except (ValueError, KeyError, TypeError) as error:
        # Only the kind of error: the answer may have names.
        log.warning("answer about %s not understood: %s", name, type(error).__name__)
        raise Skipped("windows_no_answer") from error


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
                except OSError:  # There are no more.
                    return found
    except FileNotFoundError:
        return found
    except OSError as error:
        raise Skipped("windows_no_answer") from error
