import logging
import re

import pytest

from cruzdiag import __version__, scan
from cruzdiag.model import Check, Step


@pytest.fixture
def lines(caplog):
    """Runs a scan and gives what it wrote in the log."""
    caplog.set_level(logging.INFO, "cruzdiag")

    def run(*steps, cancel=False):
        session = scan.ScanSession("no_internet", steps)
        if cancel:
            session.cancel()
        session.wait()
        return caplog.messages

    return run


def step(name, status="ok", **options):
    return Step(name, lambda context: Check(name, "replies", status), 1, 5, True, **options)


def test_each_check_has_its_time(lines):
    start, check, end = lines(step("adapter"))
    assert f"no_internet (quick), CruzDiag {__version__}, Windows" in start
    assert re.fullmatch(r"check adapter: ok \(replies\) in \d+\.\d s", check)
    assert re.fullmatch(r"scan ended: 1 of 1 checks in \d+\.\d s", end)


def test_checks_that_were_not_tested_are_written(lines):
    assert "check web: not_tested (earlier_failed)" in lines(step("dns", "critical"), step("web"))


def test_a_corrected_result_is_written(lines):
    def after(checks):
        checks[0] = Check("router", "ping_ignored", "ok")

    written = lines(step("router", "warning"), step("internet_ip", after=after))
    assert [line for line in written if "corrected" in line] == [
        "corrected router: ok (ping_ignored)"
    ]


def test_a_cancelled_scan_says_so(lines):
    slow = Step("adapter", lambda context: context.cancel.wait(5), 1, 10)
    assert lines(slow, cancel=True)[-1].startswith("scan cancelled: 0 of 1 checks")


def test_the_time_left_grows_in_a_slow_pc():
    steps = tuple(Step(name, lambda context: None, 2, 9) for name in ("memory", "startup", "web"))
    session = scan.ScanSession("no_internet", ())
    session.wait()
    session.steps = steps
    session._start, session._step_start = 0, 6  # The first one usually takes 2 s and took 6.
    assert session._seconds_left(1, 0) == 12
    session._step_start = 1
    assert session._seconds_left(1, 0) == 4  # A fast PC does not promise less than usual.
    session._step_start = 9000
    assert session._seconds_left(1, 0) == 4 * scan.SLOWEST
