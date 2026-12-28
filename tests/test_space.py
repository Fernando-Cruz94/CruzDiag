"""What takes up space. The folders are invented, except in the last test, which reads this PC."""

import subprocess
import time
from pathlib import Path

import pytest

from cruzdiag import details, i18n, space, windows
from cruzdiag.model import MB, Context, Skipped


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A Windows disk where one unit is a byte, so the files can be small."""
    monkeypatch.setattr(space, "MB", 1)
    monkeypatch.setattr(space, "SMALLEST", 1)

    class Home(type(Path())):
        anchor = str(tmp_path)  # The root of the disk.

    monkeypatch.setattr(windows, "HOME", Home(tmp_path / "Windows"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return tmp_path


def write(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_each_place_is_added_up_in_its_group_and_nothing_changes(pc):
    local = pc / "Local"
    write(local / "Google/Chrome/User Data/Default/Cache/Cache_Data/a", 100)
    write(local / "Google/Chrome/User Data/Profile 1/Code Cache/js/b", 50)
    write(local / "Mozilla/Firefox/Profiles/x.default/cache2/entries/c", 25)
    write(local / "Google/Chrome/User Data/Default/History", 9999)  # Personal: never counted.
    write(local / "NVIDIA/DXCache/d", 30)
    write(pc / "LocalLow/NVIDIA/PerDriverVersion/DXCache/e", 7)
    write(local / "Microsoft/Windows/Explorer/thumbcache_256.db", 11)
    write(local / "Microsoft/Windows/Explorer/other.db", 5000)
    write(pc / "Windows/SoftwareDistribution/Download/f", 13)
    write(pc / "$Recycle.Bin/S-1-5-21/g", 2048)
    write(pc / "Windows/MEMORY.DMP", 40)
    write(pc / "Windows/Minidump/h.dmp", 2)
    write(pc / "Windows.old/i", 500)
    write(pc / "hiberfil.sys", 3000)
    write(pc / "pagefile.sys", 90)
    before = sorted(pc.rglob("*"))
    context = Context()
    check = space.check_space(context)
    assert sorted(pc.rglob("*")) == before
    assert (check.data, check.status) == ("space_found", "ok")
    assert check.values == {
        **{"free": 0, "free_tenth": 2, "lose": 2, "lose_tenth": 5},
        **{"keep": 3, "keep_tenth": 0},
    }
    assert space.rows(context.facts) == [
        ("free", "browsers", 175),
        ("free", "graphics", 37),
        ("free", "updates", 13),
        ("free", "thumbnails", 11),
        ("lose", "recycle_bin", 2048),
        ("lose", "old_windows", 500),
        ("lose", "dumps", 42),
        ("keep", "hibernation", 3000),
        ("keep", "page_file", 90),
    ]


def test_an_empty_disk_and_one_without_the_folder_of_the_user(pc, monkeypatch):
    assert not any(space.check_space(Context()).values.values())
    monkeypatch.delenv("LOCALAPPDATA")
    write(pc / "Windows.old/a", 10)
    assert space.measure(Context()) == [("old_windows", 10)]


def test_links_are_not_followed(pc):
    write(pc / "Personal/photo.jpg", 5000)
    (pc / "$Recycle.Bin").mkdir()
    link = ["cmd", "/c", "mklink", "/J", str(pc / "$Recycle.Bin/link"), str(pc / "Personal")]
    subprocess.run(link, check=True, capture_output=True)
    assert space.measure(Context()) == []


def test_a_cancelled_count_is_not_a_result(pc):
    context = Context()
    context.cancel.set()
    with pytest.raises(Skipped):
        space.check_space(context)


def test_the_time_runs_out_and_what_was_counted_stays(pc, monkeypatch):
    write(pc / "hiberfil.sys", 10)
    write(pc / "Windows.old/a", 10)
    monkeypatch.setattr(space, "SECONDS", -1)
    assert space.measure(Context()) == [("hibernation", 10)]


@pytest.mark.parametrize(
    ("size", "unit", "text"),
    ((700, "mb", "700 MB"), (1023, "mb", "1023 MB"), (1024, "gb", "1.0 GB"), (26110, "gb", "25.4")),
)
def test_sizes_are_rounded_down(size, unit, text):
    assert space.amount(size)[0] == unit
    (row,) = details.places({"space": {"places": [("updates", size)]}})
    assert text in i18n.load("en")[row["data"]].format(**row["values"])


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_place_and_group_has_its_text(language):
    texts = i18n.load(language)
    for group, names in space.GROUPS.items():
        assert f"details.{group}_mb" in texts and f"details.{group}_gb" in texts
        assert all(f"space.{name}" in texts for name in names)


def test_this_pc_answers_soon():
    start = time.monotonic()
    context = Context()
    space.check_space(context)
    assert time.monotonic() - start < space.SECONDS + 5
    page_file = Path(windows.HOME.anchor) / "pagefile.sys"
    known = dict(windows.known(context.facts, "space", "places"))
    names = {entry.name: entry for entry in space.os.scandir(windows.HOME.anchor)}
    if page_file.name in names and names[page_file.name].stat().st_size >= space.SMALLEST * MB:
        assert known["page_file"] >= names[page_file.name].stat().st_size // MB


@pytest.mark.parametrize(
    ("size", "tenth"), ((None, 0), (50, 1), (99, 1), (102, 1), (103, 1), (205, 2))
)
def test_the_summary_says_zero_only_when_there_is_nothing(monkeypatch, size, tenth):
    monkeypatch.setattr(space, "measure", lambda context: [("browsers", size)] if size else [])
    values = space.check_space(Context()).values
    assert (values["free"], values["free_tenth"], values["lose_tenth"]) == (0, tenth, 0)
