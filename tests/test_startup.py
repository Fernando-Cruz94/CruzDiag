"""The registry is simulated, except in the last test, which reads this PC."""

import pytest

from cruzdiag import startup, windows
from cruzdiag.model import Context, Skipped

ON, OFF = b"\2\0\0", b"\3\0\0"
APPROVED = rf"{startup.VERSION}\Explorer\StartupApproved"
SHELL = rf"{startup.VERSION}\Explorer\Shell Folders"
USER, PC = startup.USER, startup.PC


@pytest.fixture
def registry(monkeypatch):
    """Fill it with ``{(root, path): values}``."""
    data = {}

    def keys(root, path):
        inside = [p[len(path) + 1 :] for r, p in data if r == root and p.startswith(path + "\\")]
        return list(dict.fromkeys(name.split("\\")[0] for name in inside))

    monkeypatch.setattr(windows, "values", lambda root, path: data.get((root, path), {}))
    monkeypatch.setattr(windows, "keys", keys)
    return data


def test_only_what_is_turned_on_counts(registry):
    registry[USER, startup.RUN[0][1]] = {"Music": "a.exe", "Chat": "b.exe", "New": "c.exe"}
    registry[USER, rf"{APPROVED}\Run"] = {"music": ON, "Chat": OFF, "Uninstalled": ON}
    assert startup.names() == ["Music", "New"]
    found = startup.check_startup(Context())
    assert (found.data, found.status, found.values) == ("startup_apps", "ok", {"n": 2})


def test_each_place_uses_its_own_list(registry):
    for (root, path, approved), mark in zip(startup.RUN, (OFF, ON, OFF), strict=True):
        registry[root, path] = {f"{approved}-{root == PC}": "a.exe"}
        registry[root, rf"{APPROVED}\{approved}"] = {f"{approved}-{root == PC}": mark}
    assert startup.names() == ["Run-True"]


def test_startup_folders(registry, tmp_path):
    for name in ("Notes.lnk", "Old.lnk", "desktop.ini"):
        (tmp_path / name).touch()
    registry[USER, SHELL] = {"Startup": str(tmp_path)}
    registry[PC, SHELL] = {"Common Startup": str(tmp_path / "missing")}
    registry[USER, rf"{APPROVED}\StartupFolder"] = {"Old.lnk": OFF}
    assert startup.names() == ["Notes"]


@pytest.mark.parametrize(("state", "on"), [(0, 0), (1, 0), (2, 1), (3, 0), (4, 1), (None, 0)])
def test_store_programs(registry, state, on):
    values = {} if state is None else {"State": state}
    registry[USER, rf"{startup.STORE}\Maker.Phone_abc\Task"] = values
    assert startup.names() == ["Phone"] * on


def test_registry_that_windows_does_not_allow(monkeypatch):
    def denied(*args):
        raise PermissionError(5, "denied")

    monkeypatch.setattr(windows.winreg, "OpenKey", denied)
    with pytest.raises(Skipped, match="windows_no_answer"):
        startup.check_startup(Context())


def test_a_startup_folder_that_windows_does_not_allow(registry, monkeypatch):
    def denied(folder):
        raise PermissionError(5, "denied")

    registry[USER, SHELL] = {"Startup": "D:/Startup"}
    monkeypatch.setattr(startup.os, "listdir", denied)
    with pytest.raises(Skipped, match="windows_no_answer"):
        startup.check_startup(Context())


def test_this_pc_answers():
    assert startup.names() == sorted(startup.names(), key=str.casefold)
    assert windows.values(PC, r"Software\CruzDiag-does-not-exist") == {}


def test_a_wrong_mark_or_a_name_of_only_spaces_does_not_stop_the_list(registry):
    """Another program can write a mark that is not bytes, which made the check fail."""
    registry[USER, startup.RUN[0][1]] = {"Music": "a.exe", " ": "b.exe"}
    registry[USER, rf"{APPROVED}\Run"] = {"Music": 3}
    assert startup.names() == ["Music"]
