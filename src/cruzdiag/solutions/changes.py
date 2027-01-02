"""The closed list of what a solution can change.

A change says what it touches, how it was and how it will be. Undoing it is the same change the
other way round. The history is a file, so nothing that comes from it is used before ``valid``.
"""

import ipaddress
import re
import winreg
from collections.abc import Callable
from dataclasses import dataclass, replace

import psutil

from cruzdiag import audio, condition, services, space, startup, windows
from cruzdiag.model import Context, Skipped
from cruzdiag.solutions import places, system
from cruzdiag.solutions.system import Refused

Value = str | int | bool | list[str] | None
Text = tuple[str, dict]  # A key of the catalog and its values.

GUID = r"\{[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}"
USER, PC = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
TCPIP = r"SYSTEM\CurrentControlSet\Services\Tcpip{}\Parameters\Interfaces"
FIREWALL = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
# The names of the command and of the registry.
PROFILES = {"Domain": "DomainProfile", "Private": "StandardProfile", "Public": "PublicProfile"}
# How each service starts in a Windows that nobody changed.
AUTOMATIC, MANUAL, DISABLED = "automatic", "manual", "disabled"
NORMAL = {
    **dict.fromkeys((*audio.SERVICES, *services.RUNNING, "mpssvc", "UsoSvc"), AUTOMATIC),
    **dict.fromkeys(("PlugPlay", "wuauserv", "BITS", "TrustedInstaller", "msiserver"), MANUAL),
}
STARTS, STATES = (AUTOMATIC, MANUAL, DISABLED), ("running", "stopped", "paused")
# Startup. Each place is a list of marks: the root and the name that Task Manager uses.
ROOTS = {"user": USER, "pc": PC}
MARKS = ("Run", "Run32", "StartupFolder")
OFF = (b"\3" + bytes(11)).hex()
STORE_OFF = 1  # Turned off by the user.


@dataclass(frozen=True)
class Change:
    kind: str
    target: str
    before: Value = None
    after: Value = None
    shown: str = ""  # Name for people. It is never used to change anything.

    def back(self) -> "Change":
        return replace(self, before=self.after, after=self.before)


@dataclass(frozen=True)
class Kind:
    write: Callable[[Change], None]
    # An action, like renewing the address, has no value to read or to give back.
    read: Callable[[str], Value] | None = None
    valid: Callable[[str, Value], bool] = lambda target, value: False
    text: Callable[[Value], Text] = lambda value: ("", {})
    admin: Callable[[str], bool] = lambda target: True
    # How Windows calls it now. Empty when there is only one, so it needs no name.
    name: Callable[[str], str] = lambda target: ""
    lost: bool = False  # It cannot come back.


def _is_guid(text: str) -> bool:
    return bool(re.fullmatch(GUID, text))


def _on(value: Value) -> Text:
    return ("value.on" if value else "value.off", {})


def _word(value: Value) -> Text:
    return (f"value.{value}", {})


# Adapters
ADAPTERS = (
    r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$a = Get-CimInstance -Namespace root/StandardCimv2 MSFT_NetAdapter |
  Select-Object InterfaceGuid, Name, ConnectorPresent, MediaConnectState, InterfaceAdminStatus
@{ adapters = @($a) }"""
    + windows.TO_JSON
)


@dataclass(frozen=True)
class Adapter:
    guid: str
    name: str
    enabled: bool
    connected: bool


def _summarize_adapters(raw: dict) -> dict:
    found = []
    for row in windows.rows(raw, "adapters"):
        if row["ConnectorPresent"] and _is_guid(row["InterfaceGuid"]):
            states = (row["InterfaceAdminStatus"] == 1, row["MediaConnectState"] == 1)
            found.append(Adapter(row["InterfaceGuid"], str(row["Name"]), *states))
    return {"adapters": found}


def adapters() -> list[Adapter]:
    """The real ones. A VPN or a virtual machine takes care of its own."""
    return windows.read(Context(), "adapters", ADAPTERS, _summarize_adapters)["adapters"]


def _adapter(guid: str) -> Value:
    return next((adapter.enabled for adapter in adapters() if adapter.guid == guid), None)


def _adapter_name(guid: str) -> str:
    return next((adapter.name for adapter in adapters() if adapter.guid == guid), guid)


# DNS
def automatic_address(guid: str) -> bool:
    """Whether the router gives this adapter its address, and so also its DNS servers."""
    return windows.values(PC, rf"{TCPIP.format('')}\{guid}").get("EnableDHCP") == 1


def _dns(guid: str) -> Value:
    """Servers written by hand. Empty when the router gives them."""
    found = []
    for version in ("", "6"):
        text = windows.values(PC, rf"{TCPIP.format(version)}\{guid}").get("NameServer")
        found += re.split(r"[ ,]+", text.strip()) if isinstance(text, str) else []
    return [server for server in found if server]


def _valid_dns(guid: str, value: Value) -> bool:
    try:
        return _is_guid(guid) and isinstance(value, list) and all(map(_is_address, value))
    except ValueError:
        return False


def _is_address(text: str) -> bool:
    return isinstance(text, str) and "%" not in text and bool(ipaddress.ip_address(text))


def _dns_text(value: Value) -> Text:
    return ("value.these", {"text": ", ".join(value)}) if value else ("value.from_router", {})


# Services
def _service(name: str, part: int) -> Value:
    try:
        return services.ask(name)[part]
    except psutil.NoSuchProcess:
        return None
    except (psutil.Error, OSError) as error:
        raise Skipped("windows_no_answer") from error


def _service_name(name: str) -> str:
    return _service(name, 0) or name


# Firewall
def _firewall(profile: str) -> Value:
    """Windows keeps it here also when the service is stopped. Without a value, it is on."""
    path = rf"{FIREWALL}\{PROFILES[profile]}"
    return windows.values(PC, path).get("EnableFirewall", 1) != 0


# Power
def _plan(target: str) -> Value:
    active = windows.values(PC, condition.PLAN_KEY).get("ActivePowerScheme")
    return active.casefold() if isinstance(active, str) else None


def _valid_plan(target: str, value: Value) -> bool:
    return not target and isinstance(value, str) and _is_guid(f"{{{value}}}")


# Startup. ``target`` is "user|Run|Name of the program".
def startup_target(entry: startup.Entry) -> str:
    return f"{'user' if entry.root == USER else 'pc'}|{entry.place}|{entry.name}"


def _mark(target: str) -> tuple[int, str, str]:
    """Root, key and name of the mark of a program."""
    root, place, name = target.split("|", 2)
    if place == "Store":
        return USER, rf"{startup.STORE}\{name}", "State"
    return ROOTS[root], rf"{startup.VERSION}\Explorer\StartupApproved\{place}", name


def _startup(target: str) -> Value:
    root, path, name = _mark(target)
    marks = {key.casefold(): mark for key, mark in windows.values(root, path).items()}
    mark = marks.get(name.casefold())
    return mark.hex() if isinstance(mark, bytes) else mark if type(mark) is int else None


def _set_startup(change: Change) -> None:
    value = bytes.fromhex(change.after) if isinstance(change.after, str) else change.after
    system.set_value(*_mark(change.target), value)


def _valid_startup(target: str, value: Value) -> bool:
    root, place, name = (target.split("|", 2) + ["", ""])[:3]
    if place == "Store":
        package, _, task = name.partition("\\")
        path = rf"{startup.STORE}\{package}"
        known = package in windows.keys(USER, startup.STORE) and task in windows.keys(USER, path)
        return root == "user" and known and type(value) is int and 0 <= value <= 4
    if root not in ROOTS or place not in MARKS or not name:
        return False
    return value is None or isinstance(value, str) and bool(re.fullmatch("([0-9a-f]{2})+", value))


def _startup_text(value: Value) -> Text:
    if type(value) is int:
        return _on(value in startup.STORE_ON)
    return _on(not value or not bytes.fromhex(value)[0] % 2)


def _startup_name(target: str) -> str:
    _, place, name = target.split("|", 2)
    return startup.shown(place, name)


# Clock
def _clock_text(value: Value) -> Text:
    """Seconds that it is ahead, in the largest unit that says something."""
    if value is None:
        return ("value.right_time", {})
    side = "ahead" if value > 0 else "behind"
    for unit, seconds in (("days", 86400), ("hours", 3600)):
        if abs(value) >= 2 * seconds:
            return (f"value.{unit}_{side}", {"n": abs(value) // seconds})
    return (f"value.minutes_{side}", {"n": max(1, abs(value) // 60)})


def _is_output(target: str) -> bool:
    return bool(re.fullmatch(rf"\{{[0-9.]+\}}\.{GUID}", target))


def _output_name(target: str) -> str:
    """The one in use needs no name. Another one only has the code that Windows gives it."""
    return "" if target == system.sound_output() else target


# Cleaning
def size(value: Value) -> Text:
    """MB, or None when it is gone."""
    if value is None:
        return ("value.deleted", {})
    end, values = space.amount(value)
    return (f"value.size_{end}", values)


KINDS = {
    "adapter": Kind(
        lambda c: system.set_adapter(c.target, c.after),
        _adapter,
        lambda guid, value: _is_guid(guid) and isinstance(value, bool),
        _on,
        name=_adapter_name,
    ),
    "renew": Kind(lambda c: system.renew_address()),
    "forget_names": Kind(lambda c: system.forget_names(), admin=lambda target: False),
    "dns": Kind(
        lambda c: system.set_dns(c.target, c.after),
        _dns,
        _valid_dns,
        _dns_text,
        name=_adapter_name,
    ),
    "clock": Kind(lambda c: system.set_clock(c.before), text=_clock_text),
    "service_start": Kind(
        lambda c: system.set_service_start(c.target, c.after),
        lambda name: _service(name, 2),
        lambda name, value: name in NORMAL and value in STARTS,
        _word,
        name=_service_name,
    ),
    "service_state": Kind(
        lambda c: system.set_service_state(c.target, c.after, _service(c.target, 1)),
        lambda name: _service(name, 1),
        lambda name, value: name in NORMAL and value in STATES,
        _word,
        name=_service_name,
    ),
    "firewall": Kind(
        lambda c: system.set_firewall(c.target, c.after),
        _firewall,
        lambda profile, value: profile in PROFILES and isinstance(value, bool),
        _on,
        name=lambda profile: profile,
    ),
    "power_plan": Kind(
        lambda c: system.set_power_plan(c.after),
        _plan,
        _valid_plan,
        lambda value: (f"value.{condition.PLANS.get(value, 'plan_other')}", {}),
        lambda target: False,
    ),
    "startup": Kind(
        _set_startup,
        _startup,
        _valid_startup,
        _startup_text,
        lambda target: target.startswith("pc|"),
        _startup_name,
    ),
    "mute": Kind(
        lambda c: system.set_mute(c.target, c.after),
        lambda device: system.sound_volume(device)["muted"],
        lambda device, value: _is_output(device) and isinstance(value, bool),
        _on,
        lambda target: False,
        _output_name,
    ),
    "volume": Kind(
        lambda c: system.set_volume(c.target, c.after),
        lambda device: system.sound_volume(device)["percent"],
        lambda device, value: _is_output(device) and type(value) is int and 0 <= value <= 100,
        lambda value: ("value.percent", {"n": value}),
        lambda target: False,
        _output_name,
    ),
    "close": Kind(lambda c: places.close(c.target), text=_word, admin=lambda target: False),
    "clean": Kind(
        lambda c: places.clean(c.target),
        text=size,
        admin=lambda name: places.PLACES[name].admin,
        lost=True,
    ),
}


def undoable(change: Change) -> bool:
    return KINDS[change.kind].read is not None


def valid(change: Change) -> bool:
    """Whether a change of the history can be used. Someone may have written in that file."""
    kind = KINDS.get(change.kind)
    if kind is None or kind.read is None or not isinstance(change.target, str):
        return False
    try:
        return all(kind.valid(change.target, value) for value in (change.before, change.after))
    except Skipped:  # Windows does not let it be checked now.
        return False


def needs_admin(change: Change) -> bool:
    return KINDS[change.kind].admin(change.target)


def read(change: Change) -> Value:
    """How it is now. Raises Refused if Windows does not say it."""
    try:
        return KINDS[change.kind].read(change.target)
    except Skipped as error:
        raise Refused("") from error


def named(change: Change) -> Change:
    """With the name that Windows gives it now, not the one written in the history."""
    return replace(change, shown=KINDS[change.kind].name(change.target))


def moving(value: Value) -> bool:
    """A service that is still starting or stopping."""
    return isinstance(value, str) and value.endswith("_pending")


def describe(change: Change) -> dict:
    """For the screen. Every text is a key of the catalog."""
    kind = KINDS[change.kind]
    known = kind.read is not None or change.kind in ("clock", "close", "clean")
    what = f"change.{change.kind}"
    if change.kind in ("close", "clean") and change.target not in places.PLACES:
        raise ValueError("Unknown place")
    return {
        "what": f"place.{change.target}" if change.kind == "clean" else what,
        "name": change.shown,
        "before": kind.text(change.before) if known else None,
        "after": kind.text(change.after) if known else None,
    }
