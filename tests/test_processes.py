"""Programs are simulated, except in the last test, which reads this PC."""

import os
from types import SimpleNamespace

import psutil
import pytest

from cruzdiag import processes

GB = 1024**3


def program(pid, name, gb=0.0, seconds=0.0, started=1.0, shared=0.0, denied=False):
    def memory():
        if denied:
            raise psutil.AccessDenied(pid)
        return SimpleNamespace(rss=int((gb + shared) * GB), private=int(gb * GB))

    class Quiet:
        def __enter__(self): ...
        def __exit__(self, *error): ...

    return SimpleNamespace(
        pid=pid,
        oneshot=Quiet,
        memory_info=memory,
        cpu_times=lambda: SimpleNamespace(user=seconds, system=0.0),
        create_time=lambda: started,
        name=lambda: name,
    )


@pytest.fixture
def measure(monkeypatch):
    """What ``top`` gives when 10 seconds pass between two lists, on 4 cores."""

    def run(before, after):
        clock = iter([100.0, 110.0])
        monkeypatch.setattr(processes.time, "monotonic", lambda: next(clock))
        monkeypatch.setattr(processes.psutil, "cpu_count", lambda: 4)
        lists = iter([before, after])
        monkeypatch.setattr(processes.psutil, "process_iter", lambda: next(lists))
        memory, processor = processes.Usage().top()
        return (
            [(name, round(value, 2)) for name, value in memory],
            [(name, round(value, 2)) for name, value in processor],
        )

    return run


def test_processes_of_one_program_are_added_up(measure):
    before = [program(10, "web.exe", 1, 100), program(11, "web.exe", 2, 0), program(12, "a.exe", 2)]
    after = [
        program(10, "web.exe", 1, 104),
        program(11, "web.exe", 2, 4),
        program(12, "a.exe", 2, 2),
    ]
    memory, processor = measure(before, after)
    assert memory == [("web.exe", 3.0), ("a.exe", 2.0)]
    assert processor == [("web.exe", 20.0), ("a.exe", 5.0)]


def test_only_the_highest_five_are_shown(measure):
    many = [program(10 + n, f"{n}.exe", n) for n in range(8)]
    memory, processor = measure(many, many)
    assert [name for name, _ in memory] == ["7.exe", "6.exe", "5.exe", "4.exe", "3.exe"]
    assert processor == []


def test_a_number_used_again_is_another_program(measure):
    _, processor = measure([program(10, "old.exe", 1, 900)], [program(10, "new.exe", 1, 4, 2.0)])
    assert processor == [("new.exe", 10.0)]


def test_shared_memory_idle_cruzdiag_and_denied_do_not_count(measure):
    found = [
        program(0, "idle", 9),
        program(os.getpid(), "cruzdiag", 9),
        program(10, "denied.exe", 9, denied=True),
        program(11, "a.exe", 1, shared=5),
    ]
    assert measure(found, found)[0] == [("a.exe", 1.0)]


def test_this_pc_answers():
    memory, _ = processes.Usage().top()
    assert 0 < len(memory) <= processes.TOP
    assert memory == sorted(memory, key=lambda item: -item[1])
