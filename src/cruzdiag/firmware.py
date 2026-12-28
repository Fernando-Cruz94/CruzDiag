"""TPM, Secure Boot and BIOS. Advanced level. It only reads.

What is off or missing is only information: the PC works without it, and Windows 11 asks for it.
"""

import re
import winreg
from datetime import date

from cruzdiag import windows
from cruzdiag.devices import NOT_A_FAULT, TURNED_OFF
from cruzdiag.model import Check, Context, Skipped, Step

SECURE_BOOT = r"SYSTEM\CurrentControlSet\Control\SecureBoot\State"
BIOS = r"HARDWARE\DESCRIPTION\System\BIOS"
# The class Win32_Tpm needs an administrator, and the list of devices does not. Other security
# chips are in the same group, so the text says if it is really a TPM.
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$d = Get-CimInstance Win32_PnPEntity -Filter "PNPClass='SecurityDevices' OR Service='TPM'" |
  Select-Object @{ n = 'Code'; e = { [int]$_.ConfigManagerErrorCode } },
    @{ n = 'Text'; e = {
      @($_.Service; $_.Name; $_.DeviceID; $_.HardwareID; $_.CompatibleID) -join ' ' } }
@{ chips = @($d) }"""
    + windows.TO_JSON
)
IS_TPM = re.compile(r"^TPM |MSFT0101|PNP0C31", re.I)
VERSION_2 = re.compile(r"MSFT0101|\b2\.0\b", re.I)


def summarize(raw: dict) -> dict:
    """Only the version and the error are kept."""
    found = []
    for row in windows.rows(raw, "chips"):
        code, text = row["Code"], row["Text"]
        if type(code) is not int or code < 0 or not isinstance(text, str):
            raise ValueError("Invalid device")
        # One that was turned off on purpose cannot be used, so it is like not having it.
        if IS_TPM.search(text) and code != TURNED_OFF and code not in NOT_A_FAULT:
            found.append((code, 2 if VERSION_2.search(text) else 1))
    return {"tpm": min(found, default=None)}  # One that works goes first.


def check_tpm(context: Context) -> Check:
    tpm = windows.read(context, "tpm", QUERY, summarize)["tpm"]
    state = windows.values(winreg.HKEY_LOCAL_MACHINE, SECURE_BOOT)
    secure = state.get("UEFISecureBootEnabled") == 1
    if tpm is None:
        return Check("tpm", "no_tpm_secure" if secure else "no_tpm_open", "ok")
    code, version = tpm
    if code:
        data = "tpm_error_secure" if secure else "tpm_error_open"
        return Check("tpm", data, "warning", {"code": code})
    values = {"major": version, "minor": 0 if version == 2 else 2}  # There are only 1.2 and 2.0.
    return Check("tpm", "tpm_secure" if secure else "tpm_open", "ok", values)


def check_bios(context: Context) -> Check:
    """Only information: an old BIOS is not a fault, and the newest one is not known offline."""
    raw = windows.values(winreg.HKEY_LOCAL_MACHINE, BIOS)
    maker, version, day = (
        value.strip() if isinstance(value := raw.get(name), str) else ""
        for name in ("BIOSVendor", "BIOSVersion", "BIOSReleaseDate")
    )
    if not version and not day:
        raise Skipped("windows_no_answer")
    context.facts["bios"] = {"version": [(maker, version)] if version else []}
    written = _date(day)
    if written is None:
        return Check("bios", "bios_no_date", "ok")
    values = {"year": written.year, "month": written.month, "day": written.day}
    return Check("bios", "bios_date", "ok", values)


def _date(text: str) -> date | None:
    """The date is always month/day/year, in any language. Very old ones have a short year."""
    found = re.fullmatch(r"(\d\d?)/(\d\d?)/(\d{4}|\d\d)", text)
    if not found:
        return None
    month, day, year = map(int, found.groups())
    try:
        return date(year + 1900 if year < 100 else year, month, day)
    except ValueError:
        return None


def bios(facts: dict) -> list[tuple[str, str]]:
    """(maker, version) that a scan already read, for the screen."""
    return windows.known(facts, "bios", "version")


STEPS = (
    Step("tpm", check_tpm, seconds=1.5, limit=windows.LIMIT, level="advanced"),
    Step("bios", check_bios, seconds=0.1, limit=10, level="advanced"),
)
