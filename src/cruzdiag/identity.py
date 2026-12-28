"""Which PC a report is about: its name, the user, and the make and model.

It is in reports and on screen, so two PCs are never confused. It never goes to the log or to a
crash report. Network addresses and serial numbers are not read here.
"""

import ctypes
import os
import re
import socket
import winreg
from ctypes import wintypes
from dataclasses import dataclass, replace

from cruzdiag import windows
from cruzdiag.model import Skipped

# What makers leave when nobody writes the real name.
EMPTY = {
    "",
    "default string",
    "invalid",
    "none",
    "not applicable",
    "not specified",
    "o.e.m.",
    "system manufacturer",
    "system product name",
    "system serial number",
    "system version",
    "to be filled by o.e.m.",
    "undefined",
    "unknown",
}
LONGEST = 40  # Of each name inside the name of a file.


@dataclass(frozen=True)
class Identity:
    """Empty means that Windows did not give it. ``hidden`` is what the user chose."""

    pc: str = ""
    user: str = ""
    model: str = ""
    board: bool = False  # A PC built from parts: ``model`` is its motherboard.
    hidden: bool = False

    def without_names(self) -> "Identity":
        return replace(self, pc="", user="", hidden=True)

    def lines(self, texts: dict[str, str]) -> list[tuple[str, str]]:
        """Label and value of each line, for the report and the terminal."""

        def name(value: str) -> str:
            return texts["identity.hidden"] if self.hidden else value or texts["identity.unknown"]

        model = self.model or texts["identity.unknown"]
        if self.board:
            model = texts["identity.board"].format(name=model)
        return [
            (texts["identity.pc"], name(self.pc)),
            (texts["identity.user"], name(self.user)),
            (texts["identity.model"], model),
        ]

    def file_part(self) -> str:
        """The names as part of a file name, or empty."""
        return "_".join(filter(None, map(_for_file, (self.pc, self.user))))


def _for_file(name: str) -> str:
    """Letters of any language stay. Spaces and what Windows does not allow become a dash."""
    return re.sub(r"[^\w.-]+|_", "-", name).strip("-.")[:LONGEST].rstrip("-.")


def read() -> Identity:
    model, board = _model()
    return Identity(pc_name(), user_name(), model, board)


def pc_name() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return os.environ.get("COMPUTERNAME", "")


def user_name() -> str:
    """Who is using this PC, also when an administrator gave the permission with another account."""
    session, user = -1, 5  # WTS_CURRENT_SESSION, WTSUserName.
    text, size = wintypes.LPWSTR(), wintypes.DWORD()
    try:
        library = windows.library("wtsapi32.dll")
        ask = library.WTSQuerySessionInformationW
        ask.argtypes = (
            wintypes.HANDLE,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(wintypes.DWORD),
        )
        library.WTSFreeMemory.argtypes = (ctypes.c_void_p,)
        if ask(None, session & 0xFFFFFFFF, user, ctypes.byref(text), ctypes.byref(size)):
            found = text.value
            library.WTSFreeMemory(text)
            if found:
                return found
    except (OSError, AttributeError):
        pass
    return os.environ.get("USERNAME", "")


def _model() -> tuple[str, bool]:
    """Windows copies here what the maker wrote in the PC, so it is read in no time."""
    try:
        found = windows.values(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS")
    except Skipped:
        return "", False

    def text(name: str) -> str:
        value = found.get(name)
        return value if isinstance(value, str) else ""

    maker = text("SystemManufacturer")
    if name := model_name(maker, text("SystemProductName"), text("SystemFamily")):
        return name, False
    board = model_name(text("BaseBoardManufacturer"), text("BaseBoardProduct"))
    return board, bool(board)


def clean(text: str | None) -> str:
    text = " ".join((text or "").split())
    return "" if text.casefold() in EMPTY else text


def model_name(maker: str | None, model: str | None, family: str | None = "") -> str:
    """Make and model, or empty if nobody wrote the model."""
    maker, model, family = clean(maker), clean(model), clean(family)
    if not model:
        return ""
    # Some makers already write their name in the model.
    name = model if model.casefold().startswith(maker.casefold()) else f"{maker} {model}"
    # Lenovo writes a code as the model and the name people know as the family.
    return f"{name} ({family})" if maker.casefold() == "lenovo" and family else name
