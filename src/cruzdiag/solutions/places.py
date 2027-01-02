"""The closed list of what can be cleaned. Nobody can add a folder to it, and no file is opened.

What belongs to Windows is cleaned by the cleaner of Windows itself. Documents, Downloads,
history, passwords and the data of the extensions of a browser are not in any place of the list.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cruzdiag import restart, space, windows
from cruzdiag.solutions import erase, system
from cruzdiag.solutions.system import Refused

UNUSED = 7  # Days. A program that is installing or open may still need its temporary files.
STUDIED = 30  # Days that the scan looks back. The reports of those failures are kept.
FREE, LOSE = "free", "lose"  # Windows makes it again, or something is lost.


@dataclass(frozen=True)
class Browser:
    shown: str
    program: str
    folders: tuple[str, ...]


BROWSERS = {
    "browser_chrome": Browser("Google Chrome", "chrome.exe", (r"Google\Chrome\User Data",)),
    "browser_edge": Browser("Microsoft Edge", "msedge.exe", (r"Microsoft\Edge\User Data",)),
    "browser_brave": Browser("Brave", "brave.exe", (r"BraveSoftware\Brave-Browser\User Data",)),
    "browser_vivaldi": Browser("Vivaldi", "vivaldi.exe", (r"Vivaldi\User Data",)),
    "browser_opera": Browser(
        "Opera", "opera.exe", ("Opera Software", r"Opera Software\Opera Stable")
    ),
    "browser_firefox": Browser("Firefox", "firefox.exe", (space.FIREFOX,)),
}


@dataclass(frozen=True)
class Place:
    group: str
    folders: Callable[[], list[Path]] = list
    days: int = 0  # Only what nobody wrote since then.
    whole: bool = False  # Each folder inside goes complete or not at all.
    cleaner: str = ""  # The one of Windows, by its name in the registry.
    admin: bool = False


def local() -> Path:
    return system.local_folder()


def _browser(name: str) -> Callable[[], list[Path]]:
    def folders() -> list[Path]:
        caches = ("cache2",) if name == "browser_firefox" else space.CACHES
        roots = [local() / folder for folder in BROWSERS[name].folders]
        return [profile / c for root in roots for profile in space._inside(root) for c in caches]

    return folders


def _graphics() -> list[Path]:
    low = local().with_name("LocalLow")
    return [local() / n for n in space.GRAPHICS] + [low / n for n in space.GRAPHICS_LOW]


def _downloads() -> list[Path]:
    """Not while an update waits for a restart, because it may still need them."""
    if any(windows.exists(windows.winreg.HKEY_LOCAL_MACHINE, key) for key in restart.KEYS):
        return []
    return [windows.HOME / "SoftwareDistribution" / "Download"]


def _for_everyone() -> Path:
    return Path(windows.HOME.anchor) / "ProgramData"


def _dumps() -> list[Path]:
    reports = _for_everyone() / "Microsoft" / "Windows" / "WER"
    return [
        *(windows.HOME / name for name in ("Minidump", "LiveKernelReports")),
        *(reports / name for name in ("ReportArchive", "ReportQueue")),
        local() / "CrashDumps",
    ]


PLACES = {
    "temporary": Place(FREE, lambda: [local() / "Temp"], UNUSED, whole=True),
    "windows_temporary": Place(
        FREE, lambda: [windows.HOME / "Temp"], UNUSED, whole=True, admin=True
    ),
    **{name: Place(FREE, _browser(name)) for name in BROWSERS},
    "graphics": Place(FREE, _graphics),
    "thumbnails": Place(FREE, cleaner="Thumbnail Cache"),
    "updates": Place(*(FREE, _downloads, UNUSED, True, "Delivery Optimization Files"), admin=True),
    "recycle_bin": Place(LOSE),
    "dumps": Place(LOSE, _dumps, STUDIED, admin=True),
    "old_windows": Place(LOSE, cleaner="Previous Installations", admin=True),
}


def measure(name: str) -> int:
    """Bytes that cleaning it would try to recover. It changes nothing. Raises Refused."""
    place = PLACES[name]
    if name == "recycle_bin":
        return system.recycle_bin_size()
    total = sum(erase.measure(folder, place.days, place.whole) for folder in place.folders())
    return total + (system.cleaner_size(place.cleaner) if place.cleaner else 0)


def is_open(name: str) -> bool:
    """Whether it is a browser that someone is using."""
    return name in BROWSERS and system.is_running(BROWSERS[name].program)


def close(name: str) -> None:
    system.close_program(BROWSERS[name].program)


def clean(name: str) -> None:
    place = PLACES[name]
    if is_open(name):  # Someone opened it again.
        raise Refused(key="solve.still_open")
    if name == "recycle_bin":
        system.empty_recycle_bin()
        return
    for folder in place.folders():
        erase.erase(folder, place.days, place.whole)
    if place.cleaner:
        system.run_cleaner(place.cleaner)
