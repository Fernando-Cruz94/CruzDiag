import json
import logging
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from cruzdiag import app, crash, i18n, network, report, scan
from cruzdiag.identity import Identity
from cruzdiag.model import Check, Step


@pytest.fixture
def crashes(tmp_path):
    return crash.CrashLog(tmp_path)


def files(crashes):
    return sorted(path.name for path in crashes.folder.iterdir())


def failing(text="bug"):
    def run(context):
        raise ValueError(text)

    return run


def good(name):
    return Step(name, lambda context: Check(name, "connected", "ok"), 1, 5)


def test_same_error_is_one_file_with_a_counter(crashes):
    problems = [crashes.record(ValueError(text), "dns") for text in ("a", "b", "c")]
    assert files(crashes) == [f"crash-{problems[0].code}.json"]
    data = json.loads((crashes.folder / files(crashes)[0]).read_text("utf-8"))
    assert data["count"] == 3 and data["message"] == "c"
    assert data["first"] == problems[0].first and data["last"] == problems[2].last


def test_other_check_type_or_version_is_another_file(crashes):
    crashes.record(ValueError(), "dns")
    crashes.record(ValueError(), "web")
    crashes.record(KeyError(), "dns")
    crashes.add("ValueError", "dns", "", version="9.9.9")
    assert len(files(crashes)) == 4


@pytest.mark.parametrize(
    "secret",
    [
        "sample.user",
        "SAMPLE-PC",
        "192.0.2.44",
        "00-00-5E-00-53-01",
        "00:00:5E:00:53:01",
        "2001:db8::1",
        "someone@example.com",
    ],
)
def test_personal_data_is_hidden(crashes, monkeypatch, secret):
    monkeypatch.setenv("USERNAME", "sample.user")
    monkeypatch.setenv("COMPUTERNAME", "SAMPLE-PC")
    crashes.record(ValueError(f"cannot use '{secret}' here"), "dns")
    text = (crashes.folder / files(crashes)[0]).read_text("utf-8")
    assert secret.lower() not in text.lower()
    assert "cannot use '[hidden]' here" in text


def test_user_folder_is_hidden_in_paths():
    assert crash.hide(r"C:\Users\Ana Example\x.txt") == r"C:\Users\[hidden]\x.txt"
    quoted = str(FileNotFoundError(2, "No such file", r"C:\Users\Ana Example\x.txt"))
    assert "Ana" not in crash.hide(quoted) and "x.txt" in crash.hide(quoted)


def test_write_failure_is_tried_only_once(crashes, monkeypatch):
    tries = []

    def no_space(problem, again):
        tries.append(problem)
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(crashes, "_write", no_space)
    problems = [crashes.record(ValueError(), "dns") for _ in range(3)]
    assert len(tries) == 1
    assert all(problem.write_error == "No space left on device" for problem in problems)


def test_blocked_folder_does_not_raise(tmp_path):
    (tmp_path / "crashes").write_text("a file, not a folder")
    assert crash.CrashLog(tmp_path).record(ValueError(), "dns").write_error


def test_damaged_report_starts_again(crashes):
    name = f"crash-{crashes.record(ValueError(), 'dns').code}.json"
    for damage in ("{", "[]", '{"first": "x", "count": null}'):
        (crashes.folder / name).write_text(damage)
        problem = crashes.record(ValueError(), "dns")
        assert problem.count == 1 and not problem.write_error


def test_only_the_newest_reports_stay(crashes):
    crashes.folder.mkdir()
    (crashes.folder / "notes.txt").write_text("not ours")
    for number in range(crash.MAX_REPORTS + 1):
        problem = crashes.record(ValueError(), f"step{number}")
        os.utime(crashes.folder / f"crash-{problem.code}.json", (number, number))
    crashes.record(ValueError(), "last")
    names = files(crashes)
    assert "notes.txt" in names and len(names) == crash.MAX_REPORTS + 1
    oldest = crash.fingerprint("ValueError", "step0", crash.__version__)
    assert f"crash-{oldest}.json" not in names


def test_old_report_in_use_does_not_hide_the_new_one(crashes, monkeypatch):
    def in_use(self, missing_ok):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(crash, "MAX_REPORTS", 1)
    monkeypatch.setattr(crash.Path, "unlink", in_use)
    problems = [crashes.record(ValueError(), step) for step in ("dns", "web", "router")]
    assert not any(problem.write_error for problem in problems)
    assert len(files(crashes)) == 3


def test_broken_check_is_reported_and_the_others_finish(crashes):
    steps = (good("adapter"), Step("dns", failing(), 1, 5), good("web"))
    session = scan.ScanSession("no_internet", steps, crashes.record)
    session.wait()
    assert [check.status for check in session.result.checks] == ["ok", "skipped", "ok"]
    (problem,) = session.result.problems
    assert (problem.kind, problem.step, problem.count) == ("ValueError", "dns", 1)
    texts = i18n.load("en")
    assert problem.code in report.render(session.result, texts, "en", Identity())


def test_error_inside_the_dns_check_is_not_a_dns_failure(crashes, monkeypatch):
    monkeypatch.setattr(network, "resolves", lambda name: 1 / 0)
    dns = next(step for step in network.STEPS if step.name == "dns")
    session = scan.ScanSession("no_internet", (dns,), crashes.record)
    session.wait()
    assert session.result.checks[0].status == "skipped"
    (problem,) = session.result.problems
    assert (problem.kind, problem.step) == ("ZeroDivisionError", "dns")
    assert problem.place.startswith("network.py:")


def test_failure_between_checks_leaves_an_incomplete_scan(crashes):
    def after(checks):
        raise KeyError("router")

    steps = (Step("adapter", good("adapter").run, 1, 5, after=after), good("web"))
    session = scan.ScanSession("no_internet", steps, crashes.record)
    session.wait()
    assert not session.result.complete
    assert session.result.problems[0].step == "scan"


@pytest.mark.parametrize(
    ("error", "cause"),
    [
        (PermissionError(13, "denied"), "permission"),
        (FileNotFoundError(2, "missing"), "missing"),
        (OSError(28, "full"), "disk_full"),
        (MemoryError(), "memory"),
        (ValueError(), "unexpected"),
    ],
)
def test_known_causes(error, cause):
    assert crash.cause_of(error) == cause


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_cause_and_place_has_its_text(crashes, language):
    texts = i18n.load(language)
    for cause in ("unexpected", "permission", "missing", "memory", "disk_full"):
        assert texts[f"cause.{cause}"] and texts[f"cause.{cause}_do"]
    for step in ("scan", "window", "start", "terminal", "dns"):
        problem = crashes.record(ValueError("bug"), step)
        assert problem.code in crash.as_text([problem], texts)


@pytest.fixture
def api(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(app, "show_message", lambda problem, language: shown.append(problem))
    api = app.Api(tmp_path / "settings.json", tmp_path / "reports")
    api.shown = shown
    return api


def test_python_failure_in_the_window_is_reported_once(api):
    api.boot()
    with pytest.raises(RuntimeError):
        api.result()  # No scan has been started.
    (problem,) = api.window_failed("RuntimeError", "No scan has been started", "")
    assert (problem["step"], problem["count"]) == ("window", 1)
    assert problem["place"].startswith("app.py:")
    assert len(files(api._crashes)) == 1 and not api.shown


def test_script_failure_is_reported_and_can_be_saved(api):
    api.boot()
    (problem,) = api.window_failed("TypeError", "x is undefined", "client.js:10")
    assert (problem["kind"], problem["place"]) == ("TypeError", "client.js:10")
    answer = api.save_problem()
    assert answer["ok"]
    assert problem["code"] in (api._folder / answer["name"]).read_text("utf-8")


def test_failure_before_the_window_is_ready_uses_a_windows_message(api):
    api.window_failed("TypeError", "x", "")
    assert len(api.shown) == 1


def test_log_is_written_and_a_blocked_folder_is_ignored(tmp_path):
    before = list(crash.log.handlers)
    try:
        crash.start_log(tmp_path)
        scan.ScanSession("no_internet", (good("adapter"),)).wait()
        assert "check adapter: ok" in (tmp_path / "logs" / "cruzdiag.log").read_text("utf-8")
        blocked = tmp_path / "blocked"
        blocked.write_text("a file, not a folder")
        crash.start_log(blocked)
        assert len(crash.log.handlers) == len(before) + 1
    finally:
        for handler in set(crash.log.handlers) - set(before):
            handler.close()
            crash.log.removeHandler(handler)
        crash.log.setLevel(logging.NOTSET)
        crash.log.propagate = True


def test_place_is_found_inside_the_exe(monkeypatch):
    # In the .exe, __file__ is a full path but the errors only say "cruzdiag\\name.py".
    code = crash.place_of.__code__.replace(co_filename="cruzdiag\\crash.py")
    monkeypatch.setattr(crash.place_of, "__code__", code)
    space = {}
    exec(compile("def own(call): call()", "cruzdiag\\app.py", "exec"), space)
    with pytest.raises(ValueError) as caught:
        space["own"](lambda: int("x"))
    assert crash.place_of(caught.value) == "app.py:1"


def test_parallel_recorders_do_not_lose_counts(tmp_path):
    def record(_):
        return crash.CrashLog(tmp_path).record(ValueError("x"), "dns").count

    with ThreadPoolExecutor(5) as pool:
        assert sorted(pool.map(record, range(15))) == list(range(1, 16))


def test_window_error_fields_cannot_put_urls_or_credentials_in_logs(api, caplog):
    api.boot()
    api.window_failed("private\nfake", "https://intranet.test/x token=private", "private.js:12")
    content = api.problem_text() + caplog.text
    content += next(api._crashes.folder.glob("*.json")).read_text("utf-8")
    assert "private" not in content and "intranet" not in content


def test_log_rotates_and_stops_on_write_error(tmp_path, monkeypatch):
    previous = crash.log.level, crash.log.propagate
    before = list(crash.log.handlers)
    try:
        crash.start_log(tmp_path)
        crash.start_log(tmp_path)
        (handler,) = set(crash.log.handlers) - set(before)
        handler.maxBytes = 120
        for n in range(12):
            crash.log.info("event %d %s", n, "x" * 50)
        assert {p.name for p in (tmp_path / "logs").iterdir()} == {
            "cruzdiag.log",
            "cruzdiag.log.1",
            "cruzdiag.log.2",
        }
        assert "event 11" in (tmp_path / "logs" / "cruzdiag.log").read_text()

        def fail():
            raise PermissionError("in use")

        monkeypatch.setattr(handler, "_open", fail)
        crash.log.error("write failure")
        assert handler not in crash.log.handlers
    finally:
        for handler in set(crash.log.handlers) - set(before):
            crash.log.removeHandler(handler)
            handler.close()
        crash.log.setLevel(previous[0])
        crash.log.propagate = previous[1]


def test_two_errors_of_one_screen_do_not_share_a_report(api):
    api.boot()
    api.window_failed("TypeError", "a", "client.js:10", ["common.js:5 guard", "client.js:10"], "x")
    api.window_failed("TypeError", "b", "common.js:99")
    assert len(files(api._crashes)) == 2
    first = next(p for p in api.crash_reports() if p["place"] == "client.js:10")
    assert first["trace"] == ["common.js:5 guard", "client.js:10"] and first["screen"] == "x"
    text = api.problem_text(True)
    assert "common.js:99" in text and "  common.js:5 guard\n  client.js:10" in text


def test_the_trace_follows_the_error_and_has_only_names_of_code(crashes):
    def inner():
        try:
            {}["C:\\Users\\sample.user"]
        except KeyError as error:
            raise ValueError("late") from error

    try:
        inner()
    except ValueError as error:
        problem = crashes.record(error, "dns")
    assert [line.split()[1] for line in problem.trace] == [
        *("inner", "test_the_trace_follows_the_error_and_has_only_names_of_code", "inner")
    ]
    assert all(crash.CODE_LINE.fullmatch(line) for line in problem.trace)
    assert "sample.user" not in str(problem.trace) and "\\" not in str(problem.trace)
    invented = ["C:\\Users\\ana\\x.py:3 run", "https://a.test/x.js:3", 7, "ok.py:3 run"]
    assert crash.clean_trace(invented) == ["ok.py:3 run"]


def test_a_python_error_of_the_window_says_the_screen_and_counts_once(api):
    api.boot()
    with pytest.raises(RuntimeError):
        api.result()
    api.window_failed("Error", "x", "", [], "results")
    (saved,) = api.crash_reports()
    assert (saved["screen"], saved["count"]) == ("results", 1) and saved["trace"]


def test_an_error_in_a_thread_of_its_own_is_reported(crashes, monkeypatch):
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    crash.watch_threads(crashes)
    thread = threading.Thread(target=lambda: 1 / 0)
    thread.start()
    thread.join()
    (problem,) = crashes.all()
    assert (problem.kind, problem.step) == ("ZeroDivisionError", "background")


def test_damaged_or_changed_reports_never_break_the_list(crashes):
    good = crashes.record(ValueError("x"), "dns")
    path = crashes.folder / files(crashes)[0]
    data = json.loads(path.read_text("utf-8"))
    old = {k: v for k, v in data.items() if k not in ("trace", "screen")}  # From before 0.10.2.
    changes = ({"count": "1"}, {"kind": 5}, {"first": "never"}, {"trace": "x"}, {"cause": "z"})
    texts = ["", "[]", "{", json.dumps(old), *(json.dumps(data | change) for change in changes)]
    for n, text in enumerate(texts):
        (crashes.folder / f"crash-{n:08X}.json").write_text(text, "utf-8")
    found = crashes.all()
    assert len(found) == 3 and {p.code for p in found} == {good.code}
    assert {p.cause for p in found} == {"unexpected"}
    # A check of the technician has no text in the client edition.
    good.step = "tpm_of_tech"
    assert "tpm_of_tech" in crash.as_text([good], i18n.load("en"))


@pytest.fixture
def after(tmp_path):
    """Runs ``code`` in another CruzDiag, which has a window open, and looks at what is left."""

    def run(code):
        start = "import os, sys; from pathlib import Path; from cruzdiag import crash\n"
        start += "s = crash.Session(Path(sys.argv[1])); crash.doing('startup')\n"
        script = tmp_path / "other.py"
        script.write_text(start + code, "utf-8")
        subprocess.run([sys.executable, str(script), str(tmp_path)], timeout=60)
        crashes = crash.CrashLog(tmp_path)
        return crash.find_closed(crashes), crashes.all()

    return run


def test_a_window_that_ends_by_itself_is_reported_the_next_time(after):
    count, (problem,) = after("os._exit(3)")
    assert count == 1
    assert (problem.kind, problem.step, problem.cause) == ("AbruptClose", "startup", "closed")


def test_a_fatal_error_says_where_the_code_was(after):
    count, (problem,) = after(
        "import faulthandler\ndef inner():\n    faulthandler._read_null()\ninner()"
    )
    assert count == 1 and "access violation" in problem.message
    assert problem.trace == ["other.py:6 <module>", "other.py:5 inner"]


def test_a_window_that_closes_well_leaves_nothing(after):
    assert after("s.end(); os._exit(0)") == (0, [])


def test_an_open_window_is_not_taken_for_a_closed_one(crashes):
    session = crash.Session(crashes.folder.parent)
    try:
        assert crash.find_closed(crashes) == 0 and session.path.exists()
    finally:
        session.end()
    assert not session.path.exists() and crash.find_closed(crashes) == 0


def test_the_file_with_everything_has_the_end_of_the_log(api):
    logs = api._crashes.folder.parent / "logs"
    logs.mkdir(parents=True)
    (logs / "cruzdiag.log").write_text("scan started\nfrom 192.0.2.44\n", "utf-8")
    api._crashes.record(ValueError("x"), "dns")
    answer = api.save_problem(True)
    text = (api._folder / answer["name"]).read_text("utf-8")
    assert "scan started" in text and "192.0.2.44" not in text and "ValueError" in text
