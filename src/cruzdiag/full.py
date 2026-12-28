"""The Full scan: every check that both editions can do, in the order they run."""

from cruzdiag import (
    condition,
    devices,
    drivers,
    events,
    firmware,
    health,
    installed,
    kernel,
    scan,
    security,
    services,
    updates,
)

# They go first: a disk that is failing matters more than a full one.
ADVANCED = (
    health.STEP,
    events.STEP,
    services.STEP,
    devices.STEP,
    updates.STEP,
    *security.STEPS,
    *firmware.STEPS,
)
# Only in the Full mode. They look further back or take longer.
HISTORY = (*kernel.STEPS, installed.RECENT, updates.FAILURES, *drivers.STEPS, *condition.STEPS)
MODES = ("quick", "full")  # The ones that both editions have.
EVERY = (*ADVANCED, *HISTORY, *scan.EVERY)
