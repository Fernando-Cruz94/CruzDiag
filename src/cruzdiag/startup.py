"""Programs that start with Windows. It only reads their names and whether they are on.

The check only gives how many there are. The names say what the person uses, so only the
technician terminal shows them and they never reach the report or the log.
"""

import os
import winreg
from dataclasses import dataclass
from pathlib import Path

from cruzdiag import windows
from cruzdiag.model import Check, Context, Skipped, Step

USER, PC = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
VERSION = r"Software\Microsoft\Windows\CurrentVersion"
RUN = (
    (USER, rf"{VERSION}\Run", "Run"),
    (PC, rf"{VERSION}\Run", "Run"),
    (PC, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "Run32"),
)
FOLDERS = ((USER, "Startup"), (PC, "Common Startup"))
STORE = (
    r"Software\Classes\Local Settings\Software\Microsoft\Windows"
    r"\CurrentVersion\AppModel\SystemAppData"
)
STORE_ON = {2, 4}  # Turned on by the user or by a company rule.


@dataclass(frozen=True)
class Entry:
    """A program turned on. ``place`` is Run, Run32, StartupFolder or Store, and says where."""

    root: int
    place: str
    name: str  # As Windows writes it, which is not always what a person knows.
    shown: str


def shown(place: str, name: str) -> str:
    """The name for people."""
    if place == "StartupFolder":
        return Path(name).stem
    if place == "Store":  # "Maker.Program_code": only the program says something to a person.
        return name.split("\\")[0].split("_")[0].split(".", 1)[-1]
    return name


def entries() -> list[Entry]:
    """Every program turned on, as in the Startup page of Task Manager."""
    found = []
    for root, path, approved in RUN:
        programs = [name for name, command in windows.values(root, path).items() if command]
        found += [Entry(root, approved, n, n) for n in _turned_on(root, approved, programs)]
    for root, folder in FOLDERS:
        path = windows.values(root, rf"{VERSION}\Explorer\Shell Folders").get(folder)
        files = _files(path) if path else []
        on = _turned_on(root, "StartupFolder", files)
        found += [Entry(root, "StartupFolder", n, shown("StartupFolder", n)) for n in on]
    for package in windows.keys(USER, STORE):
        for task in windows.keys(USER, rf"{STORE}\{package}"):
            if windows.values(USER, rf"{STORE}\{package}\{task}").get("State") in STORE_ON:
                name = rf"{package}\{task}"
                found.append(Entry(USER, "Store", name, shown("Store", name)))
    return [entry for entry in found if entry.shown.strip()]


def names() -> list[str]:
    """Their names, each one once."""
    return sorted({entry.shown.strip() for entry in entries()}, key=str.casefold)


def _turned_on(root: int, approved: str, programs: list[str]) -> list[str]:
    """Task Manager writes an odd first byte for what it turns off. No entry means on."""
    marks = windows.values(root, rf"{VERSION}\Explorer\StartupApproved\{approved}")
    marks = {name.casefold(): mark for name, mark in marks.items() if isinstance(mark, bytes)}
    return [name for name in programs if not (marks.get(name.casefold()) or b"\0")[0] % 2]


def _files(folder: str) -> list[str]:
    try:
        return [name for name in os.listdir(folder) if name.casefold() != "desktop.ini"]
    except FileNotFoundError:  # Some PCs do not have the folder.
        return []
    except OSError as error:
        raise Skipped("windows_no_answer") from error


def check_startup(context: Context) -> Check:
    """Only informs: how many are too many depends on the PC."""
    context.facts["startup"] = names()
    return Check("startup", "startup_apps", "ok", {"n": len(context.facts["startup"])})


def programs(facts: dict) -> list[str] | None:
    """Use the scan's snapshot. A skipped check must not start another registry read."""
    return facts.get("startup")


STEP = Step("startup", check_startup, seconds=0.2, limit=10)
