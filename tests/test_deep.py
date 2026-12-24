"""Deep mode: its long checks, their progress, their causes and that they never repair.

The answers of ``sfc``, ``DISM`` and ``chkdsk`` are the messages that Windows itself has, because
the real tools need an administrator. No test reads a real disk.
"""

import re
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest
from typer.testing import CliRunner

from cruzdiag import (
    admin,
    app,
    cause,
    cli,
    deep,
    disk,
    explain,
    full,
    i18n,
    model,
    report,
    runner,
    scan,
    settings,
    tech,
    windows,
)
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Context, Skipped, Step

NAMES = [step.name for step in deep.STEPS]
TOOLS = "component_store", "system_files", "file_system", "disk_read"


@pytest.fixture(autouse=True)
def allowed(monkeypatch):
    monkeypatch.setattr(admin, "is_admin", lambda: True)


def shown(check):
    """The result, once its text has been filled in the two languages."""
    for language in i18n.LANGUAGES:
        text = i18n.load(language, technician=True)[f"data.{check.data}"].format(**check.values)
        assert "{" not in text
        assert all(str(value) in text for value in check.values.values()), text
    return check.data, check.status


def raw_message(module, number):
    """The whole message, as the tool writes it. ``runner.message`` only keeps its first line."""
    handle = runner._kernel.LoadLibraryExW(str(windows.SYSTEM / module), None, runner.AS_DATA)
    text = runner.ctypes.create_unicode_buffer(4000)
    flags = runner.FROM_MODULE | runner.NO_INSERTS
    assert runner._kernel.FormatMessageW(flags, handle, number, 0, text, 4000, None)
    return text.value


@pytest.fixture
def tool(monkeypatch):
    """Each call takes the next answer, and the last one stays."""
    asked = []

    def answer(*answers):
        left = list(answers)

        def follow(context, command, timeout, part=(0, 1)):
            asked.append(command)
            found = left.pop(0) if len(left) > 1 else left[0]
            if isinstance(found, Exception):
                raise found
            return found

        monkeypatch.setattr(runner, "follow", follow)
        return asked

    return answer


# The tools of Windows


@pytest.mark.parametrize(
    ("number", "data", "status"),
    [
        (1073745930, "files_fine", "ok"),
        (1073745931, "files_damaged", "warning"),
        (1073745941, "files_unsure", "warning"),
        (1073745933, "restart_first", None),
        (1073745939, "windows_busy", None),
        (1073745934, "windows_no_answer", None),
    ],
)
def test_sfc_is_understood_by_the_number_of_its_message(tool, number, data, status):
    asked = tool((0, "\r\n 100%\r\n" + raw_message("sfc.exe", number)))
    if status is None:
        with pytest.raises(Skipped, match=data):
            deep.check_system_files(Context())
    else:
        assert shown(deep.check_system_files(Context())) == (data, status)
    assert [Path(asked[0][0]).name, *asked[0][1:]] == ["sfc.exe", "/verifyonly"]


STORE = "\nThe operation completed successfully.\n"
FINE = (0, "[===100.0%===] No component store corruption detected." + STORE)


@pytest.mark.parametrize(
    ("answers", "expected", "calls"),
    [
        ([FINE], ("store_fine", "ok"), 2),
        (
            [FINE, (0, "The component store is repairable." + STORE)],
            ("store_repairable", "warning"),
            2,
        ),
        ([(0, "The component store is repairable.")], ("store_repairable", "warning"), 1),
        ([(0, "The component store cannot be repaired.")], ("store_broken", "critical"), 1),
    ],
)
def test_the_store_only_needs_the_long_search_when_nothing_is_known(tool, answers, expected, calls):
    asked = tool(*answers)
    assert shown(deep.check_component_store(Context())) == expected
    assert [command[-1] for command in asked] == ["/CheckHealth", "/ScanHealth"][:calls]


def test_an_answer_of_dism_that_is_not_known_is_skipped(tool):
    tool((87, "Error: 87"))
    with pytest.raises(Skipped, match="windows_no_answer"):
        deep.check_component_store(Context())


CHKDSK_FINE = (0, "Stage 1\r\n" + raw_message("ulib.dll", 1125))
CHKDSK_BAD = (3, raw_message("ulib.dll", 1141))
DENIED = (3, "Access Denied")


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        ([CHKDSK_FINE, CHKDSK_FINE], ("volumes_fine", "ok")),
        ([CHKDSK_FINE, CHKDSK_BAD], ("volumes_damaged", "warning")),
        ([(3, raw_message("ulib.dll", 1127)), DENIED], ("volumes_damaged", "warning")),
        ([CHKDSK_FINE, DENIED], ("volumes_partial", "skipped")),
        ([Skipped("too_long"), CHKDSK_FINE], ("volumes_partial", "skipped")),
        ([DENIED, DENIED], None),
    ],
)
def test_chkdsk_never_calls_damaged_what_it_could_not_check(tool, monkeypatch, answers, expected):
    size = 100 * model.GB
    drives = [disk.Drive(letter, size, size) for letter in "CDR"]
    monkeypatch.setattr(disk, "read_disks", lambda c: {"windows": drives[0], "others": drives[1:]})
    monkeypatch.setattr(deep, "file_system", lambda letter: "ReFS" if letter == "R" else "NTFS")
    asked = tool(*answers)
    if expected is None:
        with pytest.raises(Skipped, match="windows_no_answer"):
            deep.check_file_system(Context())
    else:
        assert shown(deep.check_file_system(Context())) == expected
    assert [command[1:] for command in asked] == [["C:"], ["D:"]]


def test_the_file_system_of_this_pc_is_known():
    assert deep.file_system(disk.windows_letter()) in deep.CHECKED_SYSTEMS


def test_nothing_is_asked_without_the_permission(tool, monkeypatch):
    monkeypatch.setattr(admin, "is_admin", lambda: False)
    asked = tool(FINE)
    for step in deep.STEPS:
        if step.name in TOOLS:
            assert step.level == "advanced"
            with pytest.raises(Skipped, match="needs_admin"):
                step.run(Context())
    assert not asked


def test_the_code_never_repairs():
    """Not even by mistake: the options that repair are not in what CruzDiag runs."""
    folder = Path(deep.__file__).parent
    for path in folder.glob("*.py"):
        code = path.read_text("utf-8").casefold()
        if path.name == "cause.py":  # These commands are only shown.
            assert "subprocess" not in code and "runner" not in code
            continue
        for option in ("scannow", "restorehealth", "/spotfix", '"/f"', '"/r"', '"/x"', '/scan"'):
            assert option not in code, (path.name, option)
    assert "GENERIC_WRITE" not in Path(deep.__file__).read_text("utf-8")


# Running a tool


def python(code):
    return [sys.executable, "-c", code]


def test_a_tool_tells_its_progress_and_its_answer():
    context, told = Context(), []
    context.tell = told.append
    code = (
        "import sys, time\n"
        "for n in (10, 50, 90):\n"
        "    sys.stdout.buffer.write(f'Verificaci\\u00f3n {n}%\\r'.encode('utf-16-le'))\n"
        "    sys.stdout.flush(); time.sleep(0.4)\n"
        "sys.exit(7)"
    )
    number, output = runner.follow(context, python(code), 20, (0.5, 1))
    assert number == 7 and "Verificación 90%" in output
    assert told[-1] == 1 and 0.75 in told and told == sorted(told)


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (b"[=====   45.0%      ] ", 0.45),
        (b"Progress: 5 of 9 done; Stage: 80%; Total: 12%; ETA: 0:00:10", 0.12),
        ("Se completó el 7 %.".encode("utf-16-le"), 0.07),
        (b"nothing", None),
        (b"300%", None),
    ],
)
def test_percent(output, expected):
    assert runner.percent(output) == expected


@pytest.mark.parametrize("how", ("cancel", "time"))
def test_a_tool_and_its_children_end_with_the_check(tmp_path, how):
    """DISM opens another program, which must not go on alone."""
    note = tmp_path / "child"
    code = (
        "import pathlib, subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"pathlib.Path({str(note)!r}).write_text(str(child.pid)); time.sleep(60)"
    )
    context, failed = Context(), []

    def run():
        try:
            runner.follow(context, python(code), 60 if how == "cancel" else 4)
        except Skipped as skipped:
            failed.append(skipped.reason)

    worker = threading.Thread(target=run)
    worker.start()
    end = time.monotonic() + 15
    while not (note.exists() and note.read_text()) and time.monotonic() < end:
        time.sleep(0.05)
    child = psutil.Process(int(note.read_text()))
    if how == "cancel":
        context.cancel.set()
    worker.join(15)
    child.wait(10)
    assert failed == ["too_long"] and not child.is_running()


def test_a_tool_that_is_not_there_is_skipped():
    with pytest.raises(Skipped, match="windows_no_answer"):
        runner.follow(Context(), [r"C:\not\here.exe"], 5)


def test_the_real_sfc_is_understood():
    """Only its help, which needs no permission and checks nothing."""
    _, output = runner.follow(Context(), [str(windows.SYSTEM / "sfc.exe"), "/?"], 30)
    help_or_permission = (1073745921, 1073745925)
    assert any(runner.says(output, "sfc.exe", number) for number in help_or_permission)


def test_a_message_is_found_with_other_line_breaks():
    whole = raw_message("sfc.exe", 1073745930)
    assert runner.says(whole.replace(" ", "\r\n"), "sfc.exe", 1073745930)
    assert not runner.says("something else", "sfc.exe", 1073745930)
    assert not runner.says("", "sfc.exe", 1) and not runner.says("", "not-here.dll", 1)


# Reading the disks


@pytest.mark.parametrize("size", (0, 4096, deep.BLOCK, 100 * deep.BLOCK + 4096 + 7, 10**10))
def test_every_part_of_a_disk_is_read_once(size):
    found = sorted(deep.blocks(size))
    place = 0
    for start, length in found:
        assert start == place and 0 < length <= deep.BLOCK and length % deep.SECTOR == 0
        place += length
    assert size - place < deep.SECTOR


def test_a_real_file_is_read_without_changing_it(tmp_path):
    path, size = tmp_path / "disk", 2 * deep.BLOCK + 3 * deep.SECTOR
    path.write_bytes(b"x" * size)
    context = Context()
    assert deep.read_disk(context, str(path), size, 60, (0, 1)) == deep.Reading(size, size, 0)
    assert context.part.done == 1 and path.read_bytes() == b"x" * size
    with pytest.raises(OSError):
        deep.read_disk(context, str(tmp_path / "other"), size, 60, (0, 1))
    context.cancel.set()
    with pytest.raises(Skipped):
        deep.read_disk(context, str(path), size, 60, (0, 1))


class Fake:
    """A disk of 100 blocks. ``bad`` has the error of each block and how many times it gives it."""

    bad: dict[int, list[int]] = {}

    def __init__(self, path):
        if path.endswith("Drive9"):
            raise runner.ctypes.WinError(5)
        self.first = path.endswith("Drive0")

    __enter__ = lambda self: self  # noqa: E731
    __exit__ = lambda self, *error: None  # noqa: E731

    def read(self, start, size):
        errors = self.bad.get(start // deep.BLOCK) if self.first else None
        return errors.pop(0) if errors else 0


@pytest.fixture
def disks(monkeypatch):
    def have(bad=None, numbers=(0,), failing=0):
        monkeypatch.setattr(Fake, "bad", bad or {})
        monkeypatch.setattr(deep, "Source", Fake)
        rows = {n: 100 * deep.BLOCK for n in numbers}
        answers = {"internal_disks": {"sizes": rows}, "health": {"failing": failing}}
        monkeypatch.setattr(windows, "read", lambda context, name, *rest: answers[name])

    return have


@pytest.mark.parametrize(
    ("bad", "numbers", "expected"),
    [
        ({}, (0, 1), ("areas_fine", "ok")),
        ({3: [23]}, (0,), ("areas_fine", "ok")),  # The second time it could be read.
        ({3: [23, 1117]}, (1, 0), ("areas_bad", "critical")),
        ({}, (0, 9), ("disks_partial", "skipped")),
        ({3: [5]}, (0, 1), ("disks_partial", "skipped")),  # Not an error of the disk.
    ],
)
def test_only_an_area_that_fails_twice_is_bad(disks, bad, numbers, expected):
    disks(bad, numbers)
    assert shown(deep.check_disk_read(Context())) == expected


def test_a_disk_that_fails_is_not_strained(disks):
    disks({n: [23, 23] for n in range(100)})
    check = deep.check_disk_read(Context())
    assert check.values["n"] == deep.ENOUGH and check.values["percent"] < 10
    disks(failing=1)
    with pytest.raises(Skipped, match="disk_at_risk"):
        deep.check_disk_read(Context())


def test_without_time_it_says_how_much_was_read(disks, monkeypatch):
    disks()
    clock = iter(range(0, 100_000, 60))  # Each look at the clock is one minute later.
    monkeypatch.setattr(deep.time, "monotonic", lambda: next(clock))
    check = deep.check_disk_read(Context())
    assert check.data == "areas_fine" and 0 < check.values["percent"] < 50


def test_only_the_internal_disks_are_read():
    keys = ("Number", "BusType", "Size", "IsOffline")
    rows = ((0, 17, 9, False), (1, disk.USB, 9, False), (2, 11, 9, True), (3, 11, 0, False))
    raw = {"disks": [dict(zip(keys, row, strict=True)) for row in rows]}
    assert deep.internal_disks(raw) == {"sizes": {0: 9}}
    with pytest.raises(ValueError):
        deep.internal_disks({"disks": [dict(zip(keys, ("0", 17, 9, False), strict=True))]})


# Stability of the connection


def pings(*times, word="time"):
    """The answer of Windows, with None for each one that is lost."""
    rows = ["Request timed out." if n is None else f"x: {word}={n}ms TTL=55" for n in times]
    return "\r\n".join(rows)


STEADY = (20,) * deep.TESTS
LOSES = (20,) * (deep.TESTS - 3) + (None,) * 3
JUMPS = (10, 90) * (deep.TESTS // 2)


def test_the_figures_of_the_pings():
    assert deep.measure(pings(*STEADY, word="tiempo")) == deep.Line(0, 20, 0)
    assert deep.measure(pings(*LOSES)) == deep.Line(3, 20, 0)
    assert deep.measure(pings(*JUMPS)) == deep.Line(0, 50, 80)
    assert deep.measure("x: time<1ms TTL=64") == deep.Line(deep.TESTS - 1, 1, 0)
    assert deep.measure(pings(None)) is None
    assert not deep.Line(2, 149, 29).unstable


@pytest.mark.parametrize(
    ("router", "internet", "expected"),
    [
        (STEADY, STEADY, ("steady", "ok")),
        (LOSES, STEADY, ("steady", "ok")),  # A router may leave the tests for later.
        (LOSES, LOSES, ("unstable_local", "warning")),
        (STEADY, JUMPS, ("unstable_internet", "warning")),
        ((None,), JUMPS, ("unstable_internet_only", "warning")),
        (None, STEADY, ("steady_only", "ok")),
        (STEADY, (None,), None),
    ],
)
def test_it_says_on_which_side_the_connection_fails(monkeypatch, router, internet, expected):
    answers = {"192.0.2.1": router, model.PUBLIC_IPS[0]: internet}
    address = "192.0.2.1" if router else None
    monkeypatch.setattr(deep.network, "read_network", lambda context: {"router": address})
    monkeypatch.setattr(Context, "run", lambda self, command, timeout: pings(*answers[command[-1]]))
    if expected is None:
        with pytest.raises(Skipped, match="ping_no_answer"):
            deep.check_connection(Context())
    else:
        assert shown(deep.check_connection(Context())) == expected


def replies(name, n):
    return Check(name, "replies", "ok" if n == 4 else "warning", {"n": n, "total": 4})


def connection(data="steady", status="ok"):
    values = dict.fromkeys(("lost", "n", "jitter", "router_lost", "router_n", "router_jitter"), 1)
    return Check("connection", data, status, values | {"total": 60})


def test_the_long_test_has_the_last_word_over_one_lost_reply():
    checks = [replies("router", 0), replies("internet_ip", 3), connection()]
    deep.settle_replies(checks)
    assert [check.status for check in checks] == ["warning", "ok", "ok"]
    checks = [replies("internet_ip", 3), Check("connection", "ping_no_answer", "skipped")]
    deep.settle_replies(checks)
    assert checks[0].status == "warning"


# Causes


def result(*checks, mode="deep"):
    return scan.ScanResult("full", len(checks), list(checks), mode=mode)


STORE_BAD = Check("component_store", "store_repairable", "warning")
STORE_BROKEN = Check("component_store", "store_broken", "critical")
FILES_BAD = Check("system_files", "files_damaged", "warning")
FILES_UNSURE = Check("system_files", "files_unsure", "warning")
VOLUME = Check("file_system", "volumes_damaged", "warning", {"n": 1, "total": 2, "drive": "D"})
AREAS = Check("disk_read", "areas_bad", "critical", {"n": 2, "disk": 0, "percent": 9, "size": 9})


@pytest.mark.parametrize(
    ("checks", "keys", "verdict"),
    [
        ([STORE_BAD, FILES_BAD], ["component_store", "system_files"], ["fixable"]),
        ([STORE_BAD, FILES_UNSURE], ["component_store"], ["fixable"]),
        ([STORE_BROKEN, FILES_UNSURE], ["component_store_broken"], ["repair_install"]),
        (
            [VOLUME, FILES_BAD, AREAS],
            ["disk_read", "file_system", "system_files"],
            ["copy_now", "physical"],
        ),
        ([connection("unstable_local", "warning")], ["connection_local"], ["fixable"]),
        ([connection("unstable_internet_only", "warning")], ["connection_internet"], ["fixable"]),
    ],
)
def test_causes_and_conclusion(checks, keys, verdict):
    found = explain.explain(result(*checks), (), ())
    assert [root.key for root in found.causes] == keys and found.conclusion == verdict
    assert found.care  # The advice of the Full mode is here too.
    for language in i18n.LANGUAGES:
        texts = i18n.load(language, technician=True)
        for root in found.causes:
            assert all(texts[f"{root.key}.{part}"] for part in ("title", "why", "steps", "command"))
        assert all(texts[f"verdict.{key}"] for key in verdict)


def test_a_damaged_disk_may_be_behind_the_damaged_files():
    first, *others = cause.causes(result(VOLUME, FILES_BAD, AREAS))
    assert first.key == "disk_read" and {root.related for root in others} == {"disk_read"}
    (root,) = cause.causes(result(VOLUME))
    assert root.command == "chkdsk D: /scan" and root.confidence == "probable"


# The two editions


def names(*args):
    return [step.name for step in tech.plan(*args)]


def test_the_deep_mode_adds_its_checks_at_the_end():
    before = names("full", (), "advanced", "full")
    assert names("full", (), "advanced", "deep") == before + NAMES
    assert names("full", (), "basic", "deep") == names("full", (), "basic", "full") + NAMES[:1]
    assert {name for added in tech.ADDED_DEEP.values() for name in added} == set(NAMES)
    assert names("no_internet", (), "basic", "deep")[-1] == "connection"
    assert names("low_disk", (), "advanced", "deep")[-1] == "file_system"
    assert names("manual", ["disk_read"], "advanced", "deep") == ["disk_read"]
    with pytest.raises(ValueError):
        tech.plan("manual", ["disk_read"], "advanced", "full")
    assert 20 * 60 <= scan.seconds(tech.plan("full", (), "advanced", "deep")) <= 60 * 60
    assert all(step.limit > step.seconds and step.cost == "slow" for step in deep.STEPS)


def test_the_client_has_nothing_of_the_deep_mode(tmp_path):
    api = app.Api(tmp_path / "settings.json", tmp_path)
    api.accept()
    with pytest.raises(ValueError):
        api.start_scan("slow_pc", "deep")
    assert not set(NAMES) & {step.name for step in full.EVERY}
    client = i18n.load("en")
    assert not [key for key in client if key.partition(".")[2] in (*NAMES, "deep", "deep_scan")]
    # The two editions share the settings, so the client accepts the mode of the technician.
    settings.save(settings.Settings(mode="deep"), tmp_path / "settings.json")
    assert settings.load(tmp_path / "settings.json")[1] is False


def test_every_text_of_the_deep_mode_exists_and_is_used():
    en, es = (i18n.load(language, technician=True) for language in ("en", "es"))
    code = Path(deep.__file__).read_text("utf-8")
    own = {key for key in en if key.startswith("data.")} - i18n.load("en").keys()
    for key in own:
        assert f'"{key[5:]}"' in code, key
        assert set(re.findall(r"{\w+}", en[key])) == set(re.findall(r"{\w+}", es[key]))
    for name in NAMES:
        assert all(f"{part}.{name}" in texts for part in ("check", "doing") for texts in (en, es))
    for data in re.findall(r'(?:Check\([\w".]+, |Skipped\()"(\w+)"', code):
        assert f"data.{data}" in en, data


def test_the_progress_inside_a_long_check():
    gate = threading.Event()

    def long(context):
        context.tell(0.5)
        context.tell(0.2)  # It never goes back.
        gate.wait(10)
        return Check("memory", "restart_none", "ok")

    steps = (Step("memory", long, 1000, 2000), Step("dns", lambda c: Check("dns", "x", "ok"), 5, 9))
    session = scan.ScanSession("full", steps, mode="deep")
    end = time.monotonic() + 5
    while not session.progress()["part"] and time.monotonic() < end:
        time.sleep(0.01)
    time.sleep(0.3)
    progress = session.progress()
    # Half was done in less than a second, so the usual time does not count any more.
    assert progress["part"] == 50 and 5 <= progress["seconds_left"] < 20
    gate.set()
    session.wait()
    assert session.progress()["part"] == 0 and session.result.complete


@pytest.fixture
def quick_steps(monkeypatch):
    steps = (Step("system_files", lambda c: FILES_BAD, 1000, 2000, mode="deep"),)
    monkeypatch.setattr(tech, "DEEP", steps)
    monkeypatch.setattr(tech, "HISTORY", ())
    monkeypatch.setattr(tech, "ADVANCED", ())
    monkeypatch.setattr(tech, "FULL", ())


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_terminal_and_the_report_show_the_deep_mode(quick_steps, tmp_path, language):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(language, reports_folder=str(tmp_path / "reports")), path)
    done = CliRunner().invoke(cli.build(path), ["scan", "full", "--mode", "deep", "--save"])
    assert done.exit_code == 0, done.output
    texts = i18n.load(language, technician=True)
    keys = ("scan.deep_note", "scan.deep_basic", "system_files.title", "verdict.fixable")
    assert all(texts[key] in done.output for key in keys)
    assert "17 min" in done.output and "sfc /scannow" in done.output
    (saved,) = (tmp_path / "reports").iterdir()
    html = saved.read_text("utf-8")
    assert texts["mode.deep_scan"] in html and texts["data.files_damaged"] in html
    assert "scannow" not in html
    assert report.render(result(AREAS), texts, language, Identity(), "x")


def test_the_window_remembers_the_deep_mode(quick_steps, tmp_path):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    assert api.set_mode("deep")["ok"] and api.home()["mode"] == "deep"
    assert api.home()["symptoms"][-1]["seconds"] == 1000
    api.start_checks("full", [])
    api._session.wait()
    assert [root["key"] for root in api.explain()["causes"]] == ["system_files"]
    assert api.result()["mode"] == "deep"
