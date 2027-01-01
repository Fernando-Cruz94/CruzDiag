"""Which change solves each cause. The list is closed, and nothing here changes Windows.

Each solution looks at how this PC is now, not at how it was in the scan, and gives the changes
to make. None means that CruzDiag has nothing to change here.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from cruzdiag import audio, condition, disk, network, security, services, startup
from cruzdiag.model import MB, Check, Step
from cruzdiag.solutions import changes, places, system
from cruzdiag.solutions.changes import AUTOMATIC, DISABLED, NORMAL, Change
from cruzdiag.solutions.system import Refused

BALANCED = next(guid for guid, name in condition.PLANS.items() if name == "plan_balanced")
AUDIBLE = 30  # Percent. Enough to hear it without a fright.
CLOCK = 60  # Seconds. A smaller error does not reject a certificate.


@dataclass(frozen=True)
class Fix:
    """``cause`` is the key of the cause, and also of the texts of the solution (``fix.*``)."""

    cause: str
    step: Step  # The check that found it. It is repeated at the end.
    data: tuple[str, ...]  # What that check says when this is the solution.
    find: Callable[[Check], list[Change]]
    patience: float = 5  # Seconds until Windows shows the effect.
    one_by_one: bool = False  # After each change, repeat the check and stop if it is fine.
    choices: Callable[[], list[Change]] | None = None  # The technician chooses among these.
    heavy: bool = False  # Not on a disk that is failing: first its data must be copied.


def _adapter(check: Check) -> list[Change]:
    return [
        Change("adapter", adapter.guid, False, True, adapter.name)
        for adapter in changes.adapters()
        if not adapter.enabled
    ]


def _dns(check: Check) -> list[Change]:
    """Only where the router gives the address: without it, automatic DNS would be no DNS."""
    found = [Change("forget_names", "")]
    for adapter in changes.adapters():
        if adapter.connected and changes.automatic_address(adapter.guid):
            change = Change("dns", adapter.guid, None, [], adapter.name)
            if servers := changes.read(change):
                found.append(Change("dns", adapter.guid, servers, [], adapter.name))
    return found


def _clock(check: Check) -> list[Change]:
    error = round(system.clock_error())
    return [Change("clock", "", error)] if abs(error) >= CLOCK else []


def _services(names: Sequence[str], running: Sequence[str]) -> list[Change]:
    """``running`` are the ones that must be running, and not only be able to."""
    found = []
    for name in names:
        try:
            shown, state, start = services.ask(name)
        except services.psutil.NoSuchProcess:  # Nobody can turn on what is not there.
            continue
        except (services.psutil.Error, OSError) as error:
            raise Refused("") from error
        needed = name in running and state in ("stopped", "paused")
        if start == DISABLED or (needed and NORMAL[name] == AUTOMATIC != start):
            found.append(Change("service_start", name, start, NORMAL[name], shown))
        if needed:
            found.append(Change("service_state", name, state, "running", shown))
    return found


def _essential(check: Check) -> list[Change]:
    return _services((*services.RUNNING, *services.ON_DEMAND), services.RUNNING)


def _audio(check: Check) -> list[Change]:
    return _services(audio.SERVICES, audio.SERVICES)


def _volume(check: Check) -> list[Change]:
    device = system.sound_output()
    now, found = system.sound_volume(device), []
    if now["muted"]:
        found.append(Change("mute", device, True, False))
    if not now["percent"]:
        found.append(Change("volume", device, 0, AUDIBLE))
    return found


def _firewall(check: Check) -> list[Change]:
    found = _services(["mpssvc"], ["mpssvc"])
    for profile in changes.PROFILES:
        if not changes.read(Change("firewall", profile)):
            found.append(Change("firewall", profile, False, True, profile))
    return found


def _power_plan(check: Check) -> list[Change]:
    return [Change("power_plan", "", changes.read(Change("power_plan", "")), BALANCED)]


NETWORK = {step.name: step for step in network.STEPS}
CHECKS = {
    step.name: step for step in (*audio.STEPS, *condition.STEPS, *security.STEPS, *disk.STEPS)
}


def startup_changes() -> list[Change]:
    """How to turn off each program that starts with Windows. A company rule is not touched."""
    found = []
    for entry in sorted(startup.entries(), key=lambda entry: entry.shown.casefold()):
        target = changes.startup_target(entry)
        before = changes.read(Change("startup", target))
        if entry.place != "Store":
            found.append(Change("startup", target, before, changes.OFF, entry.shown))
        elif before == 2:
            found.append(Change("startup", target, before, changes.STORE_OFF, entry.shown))
    return found


def cleaning_changes() -> list[Change]:
    """What can be cleaned on the Windows disk. An open browser is closed just before."""
    found = []
    for name in places.PLACES:
        if size := places.measure(name) // MB:
            if places.is_open(name):
                shown = places.BROWSERS[name].shown
                found.append(Change("close", name, "opened", "closed", shown))
            found.append(Change("clean", name, size))
    return found


def still_there(made: Sequence[Change]) -> int:
    """MB that are still in the places that were cleaned: in use, or too recent."""
    names = [change.target for change in made if change.kind == "clean"]
    return sum(places.measure(name) // MB for name in names)


FIXES = {
    fix.cause: fix
    for fix in (
        Fix("adapter_disabled", NETWORK["adapter"], ("adapter_disabled",), _adapter, 40),
        Fix(
            "automatic_address",
            NETWORK["local_ip"],
            ("automatic_address",),
            lambda check: [Change("renew", "")],
            20,
        ),
        Fix("dns_this_pc", NETWORK["dns"], ("names_found",), _dns, 10, one_by_one=True),
        Fix("certificate", NETWORK["web"], ("certificate",), _clock),
        Fix("services", services.STEP, ("services_wrong",), _essential),
        Fix("audio", CHECKS["audio"], ("audio_stopped", "audio_disabled"), _audio),
        Fix("audio_volume", CHECKS["audio_volume"], ("volume_muted", "volume_level"), _volume),
        Fix("firewall", CHECKS["firewall"], ("firewall_off", "firewall_stopped"), _firewall),
        Fix("power_plan", CHECKS["power_plan"], ("plan_saver",), _power_plan),
        # The changes of these are the ones that the technician chooses.
        Fix(
            *("startup", startup.STEP, ("startup_apps",), lambda check: []),
            choices=startup_changes,
        ),
        Fix(
            *("windows_disk", CHECKS["windows_disk"], ("drive_free",), lambda check: [], 0),
            choices=cleaning_changes,
            heavy=True,
        ),
    )
}
