"""Deleting for real, but only in folders that the test invents, with traps around them."""

import ctypes
import os
import struct
import subprocess
import time
from pathlib import Path

import pytest

from cruzdiag.solutions import changes, erase, places, system
from cruzdiag.solutions.changes import Change

MONTHS = 90 * erase.DAY
REAL_LOCAL = system.local_folder
CLOSE = system.close_program  # The tests cannot use the one of the module.


def put(path: Path, size: int = 10, age: float = 0) -> Path:
    """A file, and how long ago it and the folders that it needed were made and written."""
    new = [folder for folder in path.parents if not folder.exists()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    for made in (path, *new) if age else ():
        _make_old(made, time.time() - age)
    return path


def _make_old(path: Path, moment: float) -> None:
    os.utime(path, (moment, moment))
    number = int((moment + erase.EPOCH) * 1e7)
    created = erase.wintypes.FILETIME(number & 0xFFFFFFFF, number >> 32)
    with erase._open(str(path), 0x100, erase.READ_AND_WRITE) as handle:
        set_time = ctypes.WinDLL("kernel32").SetFileTime
        set_time.argtypes = (erase.wintypes.HANDLE, *[ctypes.c_void_p] * 3)
        assert set_time(handle, ctypes.byref(created), None, None)


def link(path: Path, target: Path) -> None:
    """A junction, which needs no administrator."""
    path.parent.mkdir(parents=True, exist_ok=True)
    command = ["cmd.exe", "/c", "mklink", "/J", str(path), str(target)]
    subprocess.run(command, check=True, capture_output=True, timeout=30)


def become_link(folder: Path, target: Path) -> None:
    """Turn an empty folder into a junction without moving it, even while it is held open."""
    there, shown = f"\\??\\{target}".encode("utf-16-le"), str(target).encode("utf-16-le")
    names = struct.pack("<4H", 0, len(there), len(there) + 2, len(shown))
    names += there + b"\0\0" + shown + b"\0\0"
    data = struct.pack("<LHH", 0xA0000003, len(names), 0) + names
    control = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
    dword, pointer = erase.wintypes.DWORD, ctypes.c_void_p
    control.argtypes = (
        *(erase.wintypes.HANDLE, dword, ctypes.c_char_p, dword),
        *(pointer, dword, pointer, pointer),
    )
    with erase._open(str(folder), 0x100, 0x7) as handle:
        done = control(handle, 0x900A4, data, len(data), None, 0, ctypes.byref(dword()), None)
        assert done, ctypes.WinError(ctypes.get_last_error())


@pytest.fixture
def cache(tmp_path):
    return tmp_path.resolve() / "Cache"


def test_what_it_measures_is_what_it_deletes(cache):
    put(cache / "a", 100)
    put(cache / "b" / "c" / "d", 200)
    beside = put(cache.parent / "Documents" / "letter")
    assert erase.measure(cache) == 300 and (cache / "a").exists()
    erase.erase(cache)
    assert cache.is_dir() and not list(cache.iterdir()) and beside.exists()
    assert erase.measure(cache) == 0


def test_a_link_inside_is_never_followed(cache):
    personal = put(cache.parent / "Documents" / "letter", 500)
    put(cache / "a")
    link(cache / "trap", personal.parent)
    link(cache / "b" / "trap", personal.parent)
    assert erase.measure(cache) == 10
    erase.erase(cache)
    assert personal.exists() and not (cache / "a").exists()


def test_a_place_that_became_a_link_is_not_touched(cache):
    personal = put(cache.parent / "Documents" / "Cache" / "letter")
    link(cache, personal.parent)
    above = cache.parent / "Above"
    link(above, cache.parent / "Documents")  # Also when it is a folder above it.
    for folder in (cache, above / "Cache"):
        assert erase.measure(folder) == 0
        erase.erase(folder)
    assert personal.exists()


def test_a_folder_cannot_be_swapped_while_it_is_emptied(cache, monkeypatch):
    """Another program tries to change it for a link just before each file is deleted."""
    personal = put(cache.parent / "Documents" / "1")
    put(cache / "inside" / "1")
    real, tried = erase._delete_file, []

    def swap(path, before):
        for folder in (cache / "inside", cache, cache.parent):
            with pytest.raises(PermissionError):
                folder.rename(folder.with_name("moved"))
            tried.append(folder)
        real(path, before)

    monkeypatch.setattr(erase, "_delete_file", swap)
    erase.erase(cache)
    assert len(tried) == 3 and personal.exists() and not (cache / "inside").exists()


@pytest.mark.parametrize("moment", ("before", "after"))
def test_a_folder_that_becomes_a_link_while_it_is_emptied(cache, monkeypatch, moment):
    """Without moving it, which Windows allows. Nothing outside may be deleted."""
    letter = put(cache.parent / "Documents" / "letter")
    empty = letter.parent / "empty"
    empty.mkdir()
    trap, real, done = cache / "trap", erase._entries, []
    (trap / "empty").mkdir(parents=True)
    put(trap / "letter")

    def swap(folder):
        if Path(folder) != trap or done:
            return real(folder)
        done.append(folder)
        found = real(folder) if moment == "after" else None
        (trap / "letter").unlink()
        (trap / "empty").rmdir()
        become_link(trap, letter.parent)
        return found or real(folder)

    monkeypatch.setattr(erase, "_entries", swap)
    erase.erase(cache)
    assert done and letter.exists() and empty.is_dir()


def test_a_file_that_takes_the_name_of_a_folder_stays(cache, monkeypatch):
    """It is new, so it must not go in place of the old empty folder."""
    (cache / "old").mkdir(parents=True)
    _make_old(cache / "old", time.time() - MONTHS)
    os.utime(cache / "old", (time.time() - MONTHS,) * 2)
    real, done = erase._delete_folder, []

    def swap(path):
        Path(path).rmdir()
        put(Path(path))
        done.append(path)
        real(path)

    monkeypatch.setattr(erase, "_delete_folder", swap)
    erase.erase(cache, 7)
    assert done and (cache / "old").is_file()


def test_a_file_in_use_stays(cache):
    used, free = put(cache / "used"), put(cache / "free")
    with used.open("rb"):
        erase.erase(cache)
        assert used.exists() and not free.exists()


def test_recent_things_stay(cache):
    old, new = put(cache / "old", age=MONTHS), put(cache / "new")
    unpacked = put(cache / "unpacked")  # Created today, but it says that it is old.
    os.utime(unpacked, (1, 1))
    assert erase.measure(cache, 7) == 10
    erase.erase(cache, 7)
    assert not old.exists() and new.exists() and unpacked.exists()


def test_a_folder_goes_whole_or_not_at_all(cache):
    half = [put(cache / "half" / "old", age=MONTHS), put(cache / "half" / "new")]
    used = [put(cache / "used" / name, age=MONTHS) for name in "ab"]
    put(cache / "gone" / "deep" / "a", age=MONTHS)
    with used[1].open("rb"):
        assert erase.measure(cache, 7, whole=True) == 30
        erase.erase(cache, 7, whole=True)
    assert all(path.exists() for path in half + used) and not (cache / "gone").exists()


def test_a_new_empty_folder_stays(cache):
    """A program may have just made it, to use it now."""
    (cache / "new").mkdir(parents=True)
    for whole in (False, True):
        erase.erase(cache, 7, whole)
        assert (cache / "new").exists()
    erase.erase(cache)
    assert not (cache / "new").exists()


def test_a_protected_file_and_a_missing_folder(cache):
    erase.erase(cache)
    file = put(cache / "a")
    file.chmod(0o444)
    erase.erase(cache)
    assert file.exists()
    file.chmod(0o666)


# The closed list, on an invented user.
@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path.resolve() / "AppData" / "Local"
    monkeypatch.setattr(system, "local_folder", lambda: home)
    monkeypatch.setattr(places.windows, "HOME", tmp_path.resolve() / "Windows")
    monkeypatch.setattr(places.windows, "exists", lambda root, path: False)
    monkeypatch.setattr(places, "_for_everyone", lambda: tmp_path.resolve() / "ProgramData")
    monkeypatch.setattr(system, "is_running", lambda program: False)
    monkeypatch.setattr(system, "cleaner_size", lambda name: 0)
    return home


def test_only_the_cache_of_a_browser_goes(home):
    profile = home / r"Google\Chrome\User Data\Default"
    kept = [
        put(profile / name)
        for name in (
            *("Cookies", "History", "Login Data", "Bookmarks", r"Extensions\a\1.js"),
            *(r"Local Extension Settings\a\1.ldb", r"Local Storage\leveldb\1.ldb"),
            *(r"IndexedDB\a\1.ldb", r"Service Worker\CacheStorage\a\1", r"Sessions\1"),
        )
    ]
    gone = [put(profile / name / "1") for name in ("Cache", "Code Cache", "GPUCache")]
    fox = home / r"Mozilla\Firefox\Profiles\abc.default"
    kept += [put(fox / name) for name in ("places.sqlite", r"storage\default\a\1")]
    other = put(fox / "cache2" / "entries" / "1")
    assert places.measure("browser_chrome") == 30
    places.clean("browser_chrome")
    assert all(path.exists() for path in [*kept, other])
    assert not any(path.exists() for path in gone)
    places.clean("browser_firefox")
    assert all(path.exists() for path in kept) and not other.exists()


def test_every_place_leaves_the_traps_alone(home, monkeypatch):
    """Personal files next to each folder that is emptied, and a link to them inside each one."""
    monkeypatch.setattr(system, "run_cleaner", lambda name: None)
    monkeypatch.setattr(system, "empty_recycle_bin", lambda: None)
    documents = put(home.parents[1] / "Documents" / "letter", age=MONTHS)
    for profile in (r"Google\Chrome\User Data\Default", r"Mozilla\Firefox\Profiles\a"):
        (home / profile).mkdir(parents=True)
    traps, gone = [documents], []
    for name in places.PLACES:
        for n, folder in enumerate(places.PLACES[name].folders()):
            gone.append(put(folder / "old", age=MONTHS))
            traps.append(put(folder.with_name(f"{folder.name} of mine {n}") / "x", age=MONTHS))
            link(folder / "trap", documents.parent)
    assert len(gone) > 10
    for name in places.PLACES:
        places.clean(name)
    assert all(path.exists() for path in traps) and not any(path.exists() for path in gone)


def test_downloads_stay_while_an_update_waits_for_a_restart(home, monkeypatch):
    file = put(places.windows.HOME / r"SoftwareDistribution\Download\a\1", age=MONTHS)
    assert places.measure("updates") == 10
    monkeypatch.setattr(places.windows, "exists", lambda root, path: True)
    monkeypatch.setattr(system, "run_cleaner", lambda name: None)
    assert places.measure("updates") == 0
    places.clean("updates")
    assert file.exists()


def test_an_open_browser_is_not_cleaned(home, monkeypatch):
    file = put(home / r"Google\Chrome\User Data\Default\Cache\1")
    monkeypatch.setattr(system, "is_running", lambda program: program == "chrome.exe")
    with pytest.raises(system.Refused) as refused:
        places.clean("browser_chrome")
    assert refused.value.key == "solve.still_open" and file.exists()


class Browser:
    """An invented process, so no real program is ever closed."""

    def __init__(self, window: bool) -> None:
        self.window, self.ended = window, False

    def terminate(self) -> None:
        self.ended = True


@pytest.mark.parametrize("window", (True, False))
def test_a_browser_that_was_opened_again_is_not_forced(monkeypatch, window):
    hidden, again = Browser(False), Browser(window)
    running = [hidden]

    def wait(processes, seconds):
        if seconds == 3:
            running[:] = [again]
        else:
            running[:] = [p for p in running if not p.ended]

    monkeypatch.setattr(system, "_running", lambda program: list(running))
    monkeypatch.setattr(system, "_windows_of", lambda found: [1 for p in found if p.window])
    monkeypatch.setattr(system.psutil, "wait_procs", wait)
    monkeypatch.setattr(system.ctypes.windll.user32, "PostMessageW", lambda *_: None)
    if window:
        with pytest.raises(system.Refused) as refused:
            CLOSE("chrome.exe")
        assert refused.value.key == "solve.still_open"
    else:
        CLOSE("chrome.exe")  # Nothing to ask, as with the first one.
    assert again.ended is not window


def test_every_place_has_its_texts():
    from cruzdiag import i18n

    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        for name in places.PLACES:
            note = "browser" if name in places.BROWSERS else name
            assert texts[f"place.{name}"] and texts[f"place_note.{note}"]
            described = changes.describe(Change("clean", name, 2048))
            assert described["what"] == f"place.{name}"
            assert described["before"] == ("value.size_gb", {"n": 2, "tenth": 0})


# This PC, only reading.
def test_this_pc_answers():
    folder = REAL_LOCAL()
    assert folder.is_dir() and system.free_space() > 0 and system.recycle_bin_size() >= 0
    for place in places.PLACES.values():
        assert not place.cleaner or system.cleaner_size(place.cleaner) >= 0
    assert system.cleaner_size("It does not exist") == 0
    assert not system.is_running("no-such-program.exe")
