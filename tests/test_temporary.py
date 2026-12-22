import subprocess
import time
from pathlib import Path

import pytest

from cruzdiag import temporary
from cruzdiag.model import Context, Skipped


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """The only temporary folder there is."""
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setenv("TEMP", str(folder))
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "windows"))
    return folder


def write(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def check():
    found = temporary.check_temporary(Context())
    assert found.status == "ok"  # It only informs.
    return found.data, found.values["n"]


def test_sizes_are_added_up_rounded_down_and_nothing_changes(folder, monkeypatch):
    monkeypatch.setattr(temporary, "MB", 100)
    monkeypatch.setattr(temporary, "GB", 1000)
    write(folder / "a.tmp", 150)
    write(folder / "deep" / "er" / "b.tmp", 149)
    write(folder.parent / "windows" / "Temp" / "c.tmp", 600)
    before = sorted(folder.rglob("*"))
    assert check() == ("temporary_mb", 8)
    write(folder / "d.tmp", 1200)
    assert check() == ("temporary_gb", 2)
    assert sorted(folder.rglob("*")) == sorted([*before, folder / "d.tmp"])


def test_the_same_folder_counts_once(folder, monkeypatch):
    monkeypatch.setenv("SYSTEMROOT", str(folder.parent))
    monkeypatch.setenv("TEMP", str(folder.parent / "TEMP"))
    assert len(temporary.folders()) == 1


def test_links_to_other_folders_are_not_followed(folder, monkeypatch):
    monkeypatch.setattr(temporary, "MB", 1)
    write(folder.parent / "personal" / "photo.jpg", 500)
    link = ["cmd", "/c", "mklink", "/J", str(folder / "link"), str(folder.parent / "personal")]
    subprocess.run(link, check=True, capture_output=True)
    assert check() == ("temporary_mb", 0)


def test_no_folder_can_be_read(folder):
    folder.rmdir()
    with pytest.raises(Skipped, match="windows_no_answer"):
        temporary.check_temporary(Context())


def test_time_runs_out_and_keeps_what_was_counted(folder, monkeypatch):
    clock = iter([0, 1, temporary.SECONDS + 1])
    monkeypatch.setattr(temporary, "MB", 1)
    monkeypatch.setattr(temporary, "time", type("Clock", (), {"monotonic": lambda: next(clock)}))
    monkeypatch.setattr(temporary, "folders", lambda: [str(folder)])
    write(folder / "a.tmp", 5)
    write(folder / "deep" / "b.tmp", 5)
    assert check() == ("temporary_mb", 5)


def test_this_pc_answers_soon():
    start = time.monotonic()
    temporary.check_temporary(Context())
    assert time.monotonic() - start < temporary.SECONDS + 5


def test_the_module_cannot_change_files():
    code = Path(temporary.__file__).read_text("utf-8")
    assert not any(word in code for word in ("remove", "unlink", "rmtree", "open(", "shutil"))
