"""Memory and processor in use. It only reads totals, never which programs are open."""

import psutil

from cruzdiag import disk, restart, startup
from cruzdiag.model import GB, Check, Context, Skipped, Step

SECONDS = 10  # The processor jumps all the time: one reading would say nothing.


def level(percent: float, limits: tuple[int, int]) -> str:
    warning, critical = limits
    return "critical" if percent >= critical else "warning" if percent >= warning else "ok"


def check_memory(context: Context) -> Check:
    try:
        memory = psutil.virtual_memory()
    except OSError as error:
        raise Skipped("windows_no_answer") from error
    if memory.total <= 0 or not 0 <= memory.available <= memory.total:
        raise Skipped("windows_no_answer")
    used = 100 * (memory.total - memory.available) / memory.total
    # Rounded down like the free space, so the text and the status always agree.
    values = {"n": int(used), "free": memory.available // GB, "size": round(memory.total / GB)}
    return Check("memory", "memory_use", level(used, context.limits.memory), values)


def check_processor(context: Context) -> Check:
    """Average of all the cores during ``SECONDS``."""
    try:
        psutil.cpu_percent()  # Starts the count; its answer means nothing.
        context.cancel.wait(SECONDS)
        used = psutil.cpu_percent()
    except OSError as error:
        raise Skipped("windows_no_answer") from error
    if not 0 <= used <= 100:
        raise Skipped("windows_no_answer")
    values = {"n": int(used), "seconds": round(SECONDS)}
    return Check("processor", "cpu_use", level(used, context.limits.processor), values)


# The processor goes last, when CruzDiag itself is no longer asking Windows for anything.
STEPS = (
    *(step for step in disk.STEPS if step.name in ("windows_disk", "disk_type")),
    startup.STEP,
    restart.STEP,
    Step("memory", check_memory, seconds=0.1, limit=10),
    Step("processor", check_processor, seconds=SECONDS, limit=SECONDS + 10, cost="medium"),
)
