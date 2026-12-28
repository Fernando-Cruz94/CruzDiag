"""What else takes up space on the Windows disk, besides the temporary files.

It only adds up sizes: no file is opened or deleted. Each place belongs to one of three groups:
what can be recovered, what would lose something, and what must not be touched.
"""

import contextlib
import os
import time
from collections.abc import Iterator
from pathlib import Path

from cruzdiag import windows
from cruzdiag.model import MB, Check, Context, Skipped, Step
from cruzdiag.temporary import add_up

SECONDS = 15  # Longest count. What was added up until then is still true.
SMALLEST = 50  # MB. Less than this is not worth a line.
GROUPS = {
    "free": ("browsers", "graphics", "thumbnails", "updates"),
    "lose": ("recycle_bin", "dumps", "old_windows"),
    "keep": ("hibernation", "page_file"),
}
GROUP_OF = {name: group for group, names in GROUPS.items() for name in names}
# Inside the folder of each user. A browser has one of these for each profile.
CHROMIUM = (
    r"Google\Chrome\User Data",
    r"Microsoft\Edge\User Data",
    r"BraveSoftware\Brave-Browser\User Data",
    r"Vivaldi\User Data",
    r"Opera Software",
    r"Opera Software\Opera Stable",
)
CACHES = ("Cache", "Code Cache", "GPUCache")
FIREFOX = r"Mozilla\Firefox\Profiles"
GRAPHICS = (
    r"D3DSCache",
    r"NVIDIA\DXCache",
    r"NVIDIA\GLCache",
    r"AMD\DxCache",
    r"AMD\DxcCache",
    r"AMD\GLCache",
    r"AMD\VkCache",
)
GRAPHICS_LOW = (r"NVIDIA\PerDriverVersion", r"Intel\ShaderCache")


def _inside(folder: Path) -> list[Path]:
    with contextlib.suppress(OSError):
        return [Path(entry.path) for entry in os.scandir(folder) if entry.is_dir()]
    return []


def _files(folder: Path, *starts: str) -> int:
    """Bytes of the files of one folder whose names start like this."""
    total = 0
    with contextlib.suppress(OSError):
        for entry in os.scandir(folder):  # Its sizes are also there for a file in use.
            if entry.name.casefold().startswith(starts):
                with contextlib.suppress(OSError):
                    total += entry.stat(follow_symlinks=False).st_size
    return total


def places() -> Iterator[tuple[str, list[Path], int]]:
    """Name, folders to add up, and bytes already known. The one that can be huge goes last."""
    home, drive = windows.HOME, Path(windows.HOME.anchor)
    data = drive / "ProgramData"
    yield "hibernation", [], _files(drive, "hiberfil.sys")
    yield "page_file", [], _files(drive, "pagefile.sys", "swapfile.sys")
    own: list[Path] = []  # Without the folder of the user, the rest can still be read.
    if text := os.environ.get("LOCALAPPDATA"):
        local = Path(text)
        profiles = [profile for name in CHROMIUM for profile in _inside(local / name)]
        browsers = [profile / cache for profile in profiles for cache in CACHES]
        browsers += [profile / "cache2" for profile in _inside(local / FIREFOX)]
        yield "browsers", browsers, 0
        low = local.with_name("LocalLow")
        graphics = [*(local / name for name in GRAPHICS), *(low / name for name in GRAPHICS_LOW)]
        yield "graphics", graphics, 0
        explorer = local / "Microsoft" / "Windows" / "Explorer"
        yield "thumbnails", [], _files(explorer, "thumbcache_", "iconcache_")
        own = [local / "CrashDumps"]
    service = home / "ServiceProfiles" / "NetworkService" / "AppData" / "Local"
    delivery = service / "Microsoft" / "Windows" / "DeliveryOptimization" / "Cache"
    yield "updates", [home / "SoftwareDistribution" / "Download", delivery], 0
    yield "recycle_bin", [drive / "$Recycle.Bin"], 0
    reports = data / "Microsoft" / "Windows" / "WER"
    dumps = [home / "Minidump", home / "LiveKernelReports", reports, *own]
    yield "dumps", dumps, _files(home, "memory.dmp")
    yield "old_windows", [drive / name for name in ("Windows.old", "$Windows.~BT")], 0


def measure(context: Context) -> list[tuple[str, int]]:
    """Name and MB of each place that is worth a line, the biggest first."""
    end, found = time.monotonic() + SECONDS, []
    for name, folders, known in places():
        total = known + (add_up(context, [str(folder) for folder in folders], end) or 0)
        if total >= SMALLEST * MB:
            found.append((name, total // MB))
    return sorted(found, key=lambda place: -place[1])


def tenths(size: int) -> tuple[int, int]:
    """MB as whole GB and tenths, rounded down."""
    return size // 1024, size % 1024 * 10 // 1024


def amount(size: int) -> tuple[str, dict[str, int]]:
    """How to write some MB: the end of a text key and its values."""
    if size < 1024:
        return "mb", {"n": size}
    whole, tenth = tenths(size)
    return "gb", {"n": whole, "tenth": tenth}


def check_space(context: Context) -> Check:
    """Only informs: how much space is too little is said by the checks of the disks."""
    found = measure(context)
    if context.cancel.is_set():
        raise Skipped("too_long")
    context.facts["space"] = {"places": found}
    values: dict[str, int | str] = {}
    for group in GROUPS:
        size = sum(size for name, size in found if GROUP_OF[name] == group)
        whole, tenth = tenths(size)
        if size and not whole:
            tenth = max(1, tenth)  # Zero is only for nothing.
        values |= {group: whole, f"{group}_tenth": tenth}
    return Check("space", "space_found", "ok", values)


def rows(facts: dict) -> list[tuple[str, str, int]]:
    """(group, name, MB) that a scan already read, in the order of the groups."""
    found = [(GROUP_OF[name], name, size) for name, size in windows.known(facts, "space", "places")]
    return sorted(found, key=lambda row: tuple(GROUPS).index(row[0]))


STEP = Step("space", check_space, seconds=3, limit=SECONDS + 10, cost="medium")
