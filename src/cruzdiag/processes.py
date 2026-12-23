"""Programs that use the most memory and processor.

Technician only: the client edition does not include this module. Names are only shown on
screen; they never reach the report or the log.
"""

import time
from collections import Counter
from dataclasses import dataclass

import psutil

from cruzdiag.model import GB

TOP = 5


@dataclass(frozen=True)
class Process:
    name: str
    memory: int  # Bytes.
    seconds: float  # Processor time since it started.


class Usage:
    """Measures from its creation until ``top`` is called."""

    def __init__(self) -> None:
        self._start = time.monotonic()
        self._before = _read()

    def top(self) -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
        """(name, GB) and (name, percent of the whole processor), the highest first.

        A browser opens many processes, so the ones with the same name are added up.
        """
        now, elapsed = _read(), time.monotonic() - self._start
        memory, processor = Counter(), Counter()
        cores = psutil.cpu_count() or 1
        for key, process in now.items():
            before = self._before.get(key)
            memory[process.name] += process.memory / GB
            seconds = process.seconds - (before.seconds if before else 0)
            if elapsed > 0 and seconds > 0:
                processor[process.name] += 100 * seconds / elapsed / cores
        return _highest(memory), _highest(processor)


def _highest(use: Counter) -> list[tuple[str, float]]:
    return [(name, value) for name, value in use.most_common(TOP) if value >= 0.05]


def _read() -> dict[tuple[int, float], Process]:
    """Every process Windows lets us see, except CruzDiag and the idle one (0)."""
    found, own = {}, psutil.Process().pid
    for process in psutil.process_iter():
        if process.pid in (0, own):
            continue
        try:
            with process.oneshot():
                memory, times = process.memory_info(), process.cpu_times()
                # A number can be used again by another process, so the start time goes too.
                found[process.pid, process.create_time()] = Process(
                    process.name(),
                    # Neither counts well the memory that several processes share.
                    min(memory.rss, memory.private),
                    times.user + times.system,
                )
        except (psutil.Error, OSError):  # It ended, or Windows does not allow it.
            continue
    return found
