"""Devices that do not work, as Device Manager marks them. Advanced level.

It only reads. The check gives how many there are. A name may say who owns the device, so names
are only for the screen of the technician and never reach the report or the log.
"""

import re

from cruzdiag import windows
from cruzdiag.model import Check, Context, Step

NO_DRIVER = 28
TURNED_OFF = 22  # Someone did it on purpose.
NOT_A_FAULT = (45, 47)  # Not connected now, or ready to be unplugged.
TOP = 10
QUERY = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$d = Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode<>0' |
  Select-Object Name, @{ n = 'Code'; e = { [int]$_.ConfigManagerErrorCode } },
    @{ n = 'Id'; e = { "$(@($_.HardwareID)[0]) $($_.DeviceID)" } }
@{ devices = @($d) }"""
    + windows.TO_JSON
)
# Maker and model, enough to find the driver. The rest of the text may be a serial number or a
# MAC address, so it is not kept. ROOT is a device that a program made, without any hardware.
MODEL = re.compile(
    r"VEN_\w{4}&DEV_\w{4}|VID_[0-9A-F]{4}&PID_[0-9A-F]{4}|(?<=ACPI\\)\w{7,8}\b|ROOT\\\w+", re.I
)


def summarize(raw: dict) -> dict:
    found, off = [], 0
    for row in windows.rows(raw, "devices"):
        name, code, text = row["Name"], row["Code"], row["Id"]
        if type(code) is not int or code < 1 or not isinstance(text, str):
            raise ValueError("Invalid device")
        if name is not None and not isinstance(name, str):
            raise ValueError("Invalid device name")
        off += code == TURNED_OFF
        if code != TURNED_OFF and code not in NOT_A_FAULT:
            model = MODEL.search(text)
            found.append(((name or "").strip(), code, model[0].upper() if model else ""))
    return {"off": off, "devices": sorted(found)}


def check_devices(context: Context) -> Check:
    found = windows.read(context, "devices", QUERY, summarize)
    total, off = len(found["devices"]), found["off"]
    if not total:
        return Check("devices", "devices_fine", "ok", {"off": off})
    values = {"n": total, "driver": sum(code == NO_DRIVER for _, code, _ in found["devices"])}
    return Check("devices", "devices_wrong", "warning", values | {"off": off})


def problems(facts: dict) -> list[tuple[str, int, str]]:
    """(name, code of Windows, maker and model) that a scan already read, for the screen."""
    return windows.known(facts, "devices", "devices")[:TOP]


STEP = Step("devices", check_devices, seconds=1.5, limit=windows.LIMIT, level="advanced")
