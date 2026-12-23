"""Every disk is simulated, except in the last test, which reads this PC."""

import json
import sys

import pytest

from cruzdiag import disk, i18n, report, scan, windows
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Context, Skipped

GB, SATA, USB, NVME = disk.GB, 11, 7, 17


@pytest.fixture(autouse=True)
def windows_on_c(monkeypatch):
    monkeypatch.setenv("SYSTEMDRIVE", "C:")


def answer(*drives, media=4, bus=SATA):
    """What Windows gives. Each drive is (letter, GB, free GB, bus) on its own disk."""
    return {
        "drives": [
            {"DeviceID": f"{letter}:", "Size": size and size * GB, "FreeSpace": free and free * GB}
            for letter, size, free, _ in drives
        ],
        "partitions": [{"DiskNumber": n, "Letter": d[0]} for n, d in enumerate(drives)],
        "disks": [{"Number": n, "BusType": d[3]} for n, d in enumerate(drives)],
        "physical": [{"DeviceId": "0", "MediaType": media, "BusType": bus}],
    }


def context(raw):
    ready = Context()
    ready.facts["disks"] = disk.summarize(raw)
    return ready


def check(run, raw):
    found = run(context(raw))
    i18n.load("en")[f"data.{found.data}"].format(**found.values)  # Nothing is missing.
    return found


@pytest.mark.parametrize(
    ("size", "free", "status"),
    [
        (2000, 900, "ok"),
        (2000, 60, "ok"),  # 3%, but still plenty of space.
        (2000, 49, "warning"),
        (2000, 9, "critical"),
        (500, 50, "ok"),
        (500, 49, "warning"),
        (500, 10, "warning"),
        (500, 9, "critical"),
        (100, 10, "ok"),
        (100, 9, "warning"),
        (100, 5, "warning"),
        (100, 4, "critical"),
        (100, 0, "critical"),
    ],
)
def test_limits(size, free, status):
    found = check(disk.check_windows_disk, answer(("C", size, free, SATA)))
    assert found.status == status
    assert found.values == {"drive": "C", "free": free, "size": size, "n": free * 100 // size}


def test_figures_are_rounded_down():
    values = disk.Drive("C", 100 * GB, 10 * GB - 1).values
    assert (values["free"], values["n"]) == (9, 9)


def test_a_pc_with_one_disk():
    found = check(disk.check_other_disks, answer(("C", 500, 200, SATA)))
    assert (found.data, found.status) == ("no_other_disks", "ok")


def test_one_more_disk_is_shown_alone():
    found = check(disk.check_other_disks, answer(("C", 500, 200, SATA), ("D", 500, 4, SATA)))
    assert (found.data, found.status, found.values["drive"]) == ("drive_free", "critical", "D")


def test_the_worst_of_several_disks_is_shown():
    drives = ("C", 500, 1, SATA), ("D", 4000, 60, SATA), ("E", 100, 9, SATA), ("F", 500, 400, SATA)
    found = check(disk.check_other_disks, answer(*drives))
    # D has a smaller share free, but E is the one below the limits.
    assert (found.status, found.values["drive"]) == ("warning", "E")
    assert (found.values["low"], found.values["total"]) == (1, 3)


def test_external_and_recovery_drives_do_not_count():
    drives = ("C", 500, 200, SATA), ("D", 500, 1, USB), ("E", 16, 1, SATA)
    assert check(disk.check_other_disks, answer(*drives)).data == "no_other_disks"


def test_the_windows_drive_always_counts():
    assert check(disk.check_windows_disk, answer(("C", 29, 1, USB))).status == "critical"


def test_a_locked_drive_is_left_out():
    drives = ("C", 500, 200, SATA), ("D", None, None, SATA)
    assert check(disk.check_other_disks, answer(*drives)).data == "no_other_disks"
    with pytest.raises(Skipped, match="windows_no_answer"):
        disk.check_windows_disk(context(answer(("D", 500, 200, SATA))))


@pytest.mark.parametrize(("size", "free"), [(0, 0), (10, 11), (10, -1), ("10", 1)])
def test_one_odd_drive_does_not_hide_the_others(size, free):
    raw = answer(("C", 500, 200, SATA), ("D", 500, 9, SATA))
    raw["drives"].append({"DeviceID": "E:", "Size": size, "FreeSpace": free})
    assert check(disk.check_windows_disk, raw).status == "ok"
    found = check(disk.check_other_disks, raw)
    assert (found.status, found.values["drive"]) == ("critical", "D")


@pytest.mark.parametrize(
    ("media", "bus", "data"),
    [(3, SATA, "mechanical_disk"), (4, SATA, "solid_disk"), (0, NVME, "solid_disk")],
)
def test_disk_type_only_informs(media, bus, data):
    found = check(disk.check_disk_type, answer(("C", 500, 200, bus), media=media, bus=bus))
    assert (found.data, found.status) == (data, "ok")


def test_space_arrives_even_if_the_disks_are_unknown():
    raw = answer(("C", 500, 200, SATA), ("D", 500, 4, SATA))
    raw |= {"partitions": [], "disks": [], "physical": []}
    assert check(disk.check_windows_disk, raw).status == "ok"
    assert check(disk.check_other_disks, raw).status == "critical"
    with pytest.raises(Skipped, match="type_unknown"):
        disk.check_disk_type(context(raw))


@pytest.mark.parametrize("output", ["", "null", "{}", '{"drives": [{}]}'])
def test_windows_without_data_is_asked_once(monkeypatch, output):
    asked = []
    monkeypatch.setattr(Context, "run", lambda *a, **k: asked.append(1) or output)
    ready = Context()
    for step in disk.STEPS:
        with pytest.raises(Skipped, match="windows_no_answer"):
            step.run(ready)
    assert len(asked) == 1


def test_a_full_disk_does_not_stop_the_other_checks(monkeypatch):
    raw = json.dumps(answer(("C", 500, 1, SATA), ("D", 500, 300, SATA)))
    monkeypatch.setattr(Context, "run", lambda *a, **k: raw)
    session = scan.ScanSession("low_disk")
    session.wait()
    result = session.result
    assert [c.status for c in result.checks] == ["critical", "ok", "ok", "ok"]
    assert result.complete and not result.sample and not result.offline
    html = report.render(result, i18n.load("es"), "es", Identity())
    assert "C: 1 GB libres de 500 GB (0 %)" in html and "de ejemplo" not in html


def test_a_check_cannot_hold_a_name():
    Check("windows_disk", "drive_free", "ok", {"drive": "C"})
    with pytest.raises(ValueError):
        Check("windows_disk", "drive_free", "ok", {"drive": "Office-PC"})


def test_the_query_only_reads():
    words = {word for word in disk.QUERY.replace("(", " ").split() if "-" in word[1:]}
    verbs = {word for word in words if word[0].isupper()}
    assert verbs == {"Get-CimInstance", "Select-Object", "Where-Object", "ConvertTo-Json"}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_this_pc_answers():
    data = windows.read(Context(), "disks", disk.QUERY, disk.summarize)
    assert data["windows"].size > 0
