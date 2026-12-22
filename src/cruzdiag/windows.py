"""Asks Windows for data with PowerShell. It only reads."""

import json
import os
from collections.abc import Callable
from pathlib import Path

from cruzdiag.model import Context, Skipped

SYSTEM = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"


def read(context: Context, name: str, query: str, summarize: Callable[[dict], dict]) -> dict:
    """Answer of ``query``. Windows is asked once per scan and ``name``, even if it fails."""
    if name not in context.facts:
        try:
            context.facts[name] = _ask(context, query, summarize)
        except Skipped as skipped:
            context.facts[name] = skipped
    answer = context.facts[name]
    if isinstance(answer, Skipped):
        raise Skipped(answer.reason) from answer
    return answer


def _ask(context: Context, query: str, summarize: Callable[[dict], dict]) -> dict:
    powershell = SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    output = context.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", query], timeout=20
    )
    try:
        return summarize(json.loads(output))
    except (ValueError, KeyError, TypeError) as error:
        raise Skipped("windows_no_answer") from error
