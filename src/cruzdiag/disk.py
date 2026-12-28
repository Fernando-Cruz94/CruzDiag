"""Free space of the internal drives and type of the Windows disk.

Everything here only reads the figures Windows already has. No folder or file is opened.
"""

import os
import re
from dataclasses import dataclass

from cruzdiag import windows
from cruzdiag.crash import log
from cruzdiag.model import GB, Check, Context, Limits, Skipped, Step

# Makers fill their small recovery drives on purpose. The Windows drive always counts.
SMALLEST = 32 * GB

# Values of MSFT_Disk (BusType) and MSFT_PhysicalDisk (MediaType).
FIREWIRE, USB, ISCSI, SD_CARD, VIRTUAL_FILE, NVME = 4, 7, 9, 12, 15, 17
NOT_INTERNAL = {FIREWIRE, USB, ISCSI, SD_CARD, VIRTUAL_FILE}
MECHANICAL, SOLID = 3, 4
# The disks behind the drives may be unknown to Windows; the free space must still arrive.
QUERY = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$n = @{ Namespace = 'root/Microsoft/Windows/Storage' }
$v = Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' |
  Select-Object DeviceID, Size, FreeSpace
$p = $d = $m = @()
try {
  $p = Get-CimInstance @n MSFT_Partition | Where-Object { $_.DriveLetter } |
    Select-Object DiskNumber, @{ n = 'Letter'; e = { [string]$_.DriveLetter } }
  $d = Get-CimInstance @n MSFT_Disk | Select-Object Number, BusType
  $m = Get-CimInstance @n MSFT_PhysicalDisk | Select-Object DeviceId, MediaType, BusType
} catch { }
@{ drives = @($v); partitions = @($p); disks = @($d); physical = @($m) } |
  ConvertTo-Json -Depth 3 -Compress
"""


@dataclass(frozen=True)
class Drive:
    letter: str
    size: int
    free: int

    def status(self, limits: Limits) -> str:
        pairs = zip(limits.disk_percent, limits.disk_gb, strict=True)
        warning, critical = (
            self.free < self.size * percent / 100 and self.free < space * GB
            for percent, space in pairs
        )
        return "critical" if critical else "warning" if warning else "ok"

    @property
    def values(self) -> dict[str, int | str]:
        """Rounded down, so the text never shows more space than there is."""
        return {
            "drive": self.letter,
            "free": self.free // GB,
            "size": self.size // GB,
            "n": self.free * 100 // self.size,
        }


def windows_letter() -> str:
    return os.environ.get("SYSTEMDRIVE", "C:")[:1].upper()


def read_disks(context: Context) -> dict:
    return windows.read(context, "disks", QUERY, summarize)


def _drive(row: dict) -> Drive | None:
    """None if its figures make no sense. A drive locked by BitLocker has no size."""
    size, free, device = row["Size"], row["FreeSpace"], row["DeviceID"]
    if type(size) is not int or type(free) is not int or size <= 0 or not 0 <= free <= size:
        return None
    if not isinstance(device, str) or not re.fullmatch(r"[A-Za-z]:", device):
        return None
    return Drive(device[0].upper(), size, free)


def summarize(raw: dict) -> dict:
    """The Windows drive, the other internal drives and the type of the Windows disk."""
    main = windows_letter()
    for key in ("drives", "partitions", "disks", "physical"):
        windows.rows(raw, key)
    number = {p["Letter"].upper(): p["DiskNumber"] for p in raw["partitions"]}
    bus = {d["Number"]: d["BusType"] for d in raw["disks"]}
    # One odd drive must not hide the others. Without the Windows one, its check is skipped.
    drives = [drive for row in raw["drives"] if (drive := _drive(row))]
    if left_out := len(raw["drives"]) - len(drives):
        log.info("drives without usable figures: %s", left_out)
    physical = next(
        (p for p in raw["physical"] if p["DeviceId"] == str(number.get(main))),
        {"MediaType": None, "BusType": None},
    )
    solid = physical["MediaType"] == SOLID or physical["BusType"] == NVME
    mechanical = physical["MediaType"] == MECHANICAL
    return {
        "windows": next((d for d in drives if d.letter == main), None),
        "others": [
            d
            for d in drives
            if d.letter != main
            and d.size >= SMALLEST
            and bus.get(number.get(d.letter)) not in NOT_INTERNAL
        ],
        "type": "solid_disk" if solid else "mechanical_disk" if mechanical else "",
    }


def check_windows_disk(context: Context) -> Check:
    drive = read_disks(context)["windows"]
    if drive is None:
        raise Skipped("windows_no_answer")
    return Check("windows_disk", "drive_free", drive.status(context.limits), drive.values)


def check_other_disks(context: Context) -> Check:
    """One result for all of them: the drive with the worst status and least space."""
    drives = read_disks(context)["others"]
    if not drives:
        return Check("other_disks", "no_other_disks", "ok")
    order, status = ("critical", "warning", "ok"), {d: d.status(context.limits) for d in drives}
    worst = min(drives, key=lambda d: (order.index(status[d]), d.free / d.size))
    if len(drives) == 1:
        return Check("other_disks", "drive_free", status[worst], worst.values)
    low = sum(status[d] != "ok" for d in drives)
    values = {**worst.values, "low": low, "total": len(drives)}
    return Check("other_disks", "drives_free", status[worst], values)


def check_disk_type(context: Context) -> Check:
    """Only informs: a mechanical disk is slower, but nothing is wrong with it."""
    kind = read_disks(context)["type"]
    if not kind:
        raise Skipped("type_unknown")
    return Check("disk_type", kind, "ok")


STEPS = (
    Step("windows_disk", check_windows_disk, seconds=2, limit=windows.LIMIT),
    Step("other_disks", check_other_disks, seconds=0.2, limit=windows.LIMIT),
    Step("disk_type", check_disk_type, seconds=0.2, limit=windows.LIMIT),
)
