"""An invented Windows that can be broken and changed. No test of the solutions uses the real one.

The checks and the solutions both read from it, so a solution is only right when the same check
that found the problem sees that it is gone.
"""

from dataclasses import replace

import psutil

from cruzdiag import audio, condition, network, services, startup, windows
from cruzdiag.model import GB, MB
from cruzdiag.solutions import changes, engine, fixes, places, system

CARD = "{11111111-2222-3333-4444-555555555555}"
WIFI = "{66666666-7777-8888-9999-AAAAAAAAAAAA}"
OUTPUT = "{0.0.0.00000000}.{aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee}"
SAVER = next(guid for guid, name in condition.PLANS.items() if name == "plan_saver")
USER, PC = changes.USER, changes.PC
RUN = startup.RUN[0][1]


class FakeWindows:
    def __init__(self, patch) -> None:
        self.registry: dict = {(PC, condition.PLAN_KEY): {"ActivePowerScheme": fixes.BALANCED}}
        for guid in (CARD, WIFI):
            self.registry[self.interface(guid)] = {"EnableDHCP": 1, "NameServer": ""}
        for profile in changes.PROFILES.values():
            self.registry[PC, rf"{changes.FIREWALL}\{profile}"] = {"EnableFirewall": 1}
        self.services = {name: ["stopped", start] for name, start in changes.NORMAL.items()}
        for name in (*services.RUNNING, *audio.SERVICES, "mpssvc"):
            self.services[name][0] = "running"
        self.adapters = {CARD: ["Ethernet", True], WIFI: ["Wi-Fi", True]}
        self.address = "192.0.2.10"
        self.clock = 0
        self.volume = {"percent": 40, "muted": False}
        self.other_firewall = False
        self.places = dict.fromkeys(places.PLACES, 0)  # MB in each one.
        self.stays: dict[str, int] = {}  # MB that are in use.
        self.open = ""  # A browser that someone is using.
        self.free = 300 * 1024  # MB
        self.failing_disk = False
        self.done: list[tuple] = []  # Every change that was asked for.
        self.refuses: set[str] = set()  # Functions that Windows does not allow.
        self.useless: set[str] = set()  # Functions that say yes and change nothing.
        self._install(patch)

    @staticmethod
    def interface(guid: str) -> tuple[int, str]:
        return PC, rf"{changes.TCPIP.format('')}\{guid}"

    def _install(self, patch) -> None:
        patch(windows, "values", lambda root, path: dict(self.registry.get((root, path), {})))
        patch(windows, "keys", self._keys)
        patch(windows, "_ask", self._ask)
        patch(services, "ask", self._service)
        patch(audio, "ask_service", lambda name: self._service(name)[1:])
        patch(audio, "ask_sound", self._sound)
        patch(network, "resolves", lambda name: self.dns_works())
        patch(network, "open_plain_page", lambda: "ok")
        patch(network, "open_secure_page", lambda: "certificate" if abs(self.clock) > 60 else "ok")
        patch(system, "clock_error", lambda: self.clock)
        patch(system, "sound_output", lambda: OUTPUT)
        patch(system, "sound_volume", lambda device: dict(self.volume))
        patch(places, "measure", lambda name: self.places[name] * MB)
        patch(system, "free_space", lambda: self.free * MB)
        patch(places, "is_open", lambda name: name == self.open)
        patch(places, "clean", lambda name: self._change("clean", (name,)))
        patch(places, "close", lambda name: self._change("close", (name,)))
        for name in (
            *("set_adapter", "set_dns", "forget_names", "renew_address", "set_service_start"),
            *("set_service_state", "set_firewall", "set_power_plan", "set_value", "set_clock"),
            *("set_mute", "set_volume"),
        ):
            patch(system, name, lambda *values, name=name: self._change(name, values))
        # Nobody has to wait for an invented Windows.
        patch(engine, "PAUSE", 0)
        patch(engine, "EFFECT", 0)
        quick = {key: replace(fix, patience=0) for key, fix in fixes.FIXES.items()}
        patch(engine, "FIXES", quick)

    def _change(self, name: str, values: tuple) -> None:
        self.done.append((name, *values))
        if name in self.refuses:
            raise system.Refused("Access is denied.")
        if name not in self.useless:
            getattr(self, f"_{name}")(*values)

    # What the checks read.
    def _keys(self, root: int, path: str) -> list[str]:
        inside = [p[len(path) + 1 :] for r, p in self.registry if r == root and path + "\\" in p]
        return list(dict.fromkeys(name.split("\\")[0] for name in inside))

    def _service(self, name: str) -> tuple[str, str, str]:
        if name not in self.services:
            raise psutil.NoSuchProcess(0, name)
        return (f"The {name} service", *self.services[name])

    def _sound(self) -> dict:
        return {"form": 1, "outputs": 1, "microphones": 0, "volume": dict(self.volume)}

    def dns_works(self) -> bool:
        return all(not self.registry[self.interface(guid)]["NameServer"] for guid in self.adapters)

    def _ask(self, context, name, query, summarize, timeout) -> dict:
        return summarize(getattr(self, f"_raw_{name}")())

    def _raw_adapters(self) -> dict:
        return {
            "adapters": [
                {
                    "InterfaceGuid": guid,
                    "Name": name,
                    "ConnectorPresent": True,
                    "MediaConnectState": 1 if on else 2,
                    "InterfaceAdminStatus": 1 if on else 2,
                    "InterfaceIndex": n,
                    "InterfaceType": 6,
                }
                for n, (guid, (name, on)) in enumerate(self.adapters.items())
            ]
        }

    def _raw_network(self) -> dict:
        address = {"InterfaceIndex": 0, "IPAddress": self.address, "AddressState": 4, "Store": 1}
        route = {"InterfaceIndex": 0, "NextHop": "192.0.2.1", "Store": 1}
        route |= {"RouteMetric": 0, "InterfaceMetric": 5}
        return self._raw_adapters() | {"addresses": [address], "routes": [route]}

    def _raw_firewall(self) -> dict:
        profiles = [
            {"On": self.registry[PC, rf"{changes.FIREWALL}\{name}"]["EnableFirewall"]}
            for name in changes.PROFILES.values()
        ]
        products = [{"State": 0x1000}] if self.other_firewall else []
        return {"profiles": profiles, "products": products}

    def _raw_disks(self) -> dict:
        drive = {"DeviceID": "C:", "Size": 500 * GB, "FreeSpace": self.free * MB}
        return {"drives": [drive], "partitions": [], "disks": [], "physical": []}

    def _raw_health(self) -> dict:
        disk = {"DeviceId": "0", "Bus": 17, "Health": 2 if self.failing_disk else 0}
        return {"disks": [disk], "wear": [], "predicted": []}

    # What the solutions change.
    def _clean(self, name):
        stays = self.stays.get(name, 0)
        self.free += self.places[name] - stays
        self.places[name] = stays

    def _close(self, name):
        self.open = ""

    def _set_adapter(self, guid, on):
        self.adapters[guid][1] = on

    def _set_dns(self, guid, servers):
        self.registry[self.interface(guid)]["NameServer"] = ",".join(servers)

    def _forget_names(self):
        pass

    def _renew_address(self):
        self.address = "192.0.2.10"

    def _set_service_start(self, name, start):
        self.services[name][1] = start

    def _set_service_state(self, name, state, now):
        self.services[name][0] = state

    def _set_firewall(self, profile, on):
        self.registry[PC, rf"{changes.FIREWALL}\{changes.PROFILES[profile]}"] = {
            "EnableFirewall": int(on)
        }

    def _set_power_plan(self, guid):
        self.registry[PC, condition.PLAN_KEY]["ActivePowerScheme"] = guid

    def _set_value(self, root, path, name, value):
        values = self.registry.setdefault((root, path), {})
        if value is None:
            values.pop(name, None)
        else:
            values[name] = value

    def _set_clock(self, expected):
        self.clock = 0

    def _set_mute(self, device, on):
        self.volume["muted"] = on

    def _set_volume(self, device, percent):
        self.volume["percent"] = percent

    def state(self) -> str:
        """All of it, to see that nothing changed or that everything came back."""
        registry = {key: values for key, values in self.registry.items() if values}
        parts = (registry, self.services, self.adapters, self.address, self.clock, self.volume)
        parts += (self.places, self.open, self.free)
        return repr(parts)

    # How to break it for each cause.
    def break_for(self, cause: str) -> None:
        getattr(self, f"break_{cause}")()

    def break_adapter_disabled(self):
        for adapter in self.adapters.values():
            adapter[1] = False

    def break_automatic_address(self):
        self.address = "169.254.1.2"

    def break_dns_this_pc(self):
        self.registry[self.interface(CARD)]["NameServer"] = "192.0.2.53,192.0.2.54"

    def break_certificate(self):
        self.clock = -3 * 365 * 86400

    def break_services(self):
        self.services["CryptSvc"] = ["stopped", "disabled"]
        self.services["wuauserv"] = ["stopped", "disabled"]

    def break_audio(self):
        self.services["Audiosrv"] = ["stopped", "disabled"]
        self.services["AudioEndpointBuilder"] = ["stopped", "automatic"]

    def break_audio_volume(self):
        self.volume = {"percent": 0, "muted": True}

    def break_firewall(self):
        for profile in ("StandardProfile", "PublicProfile"):
            self.registry[PC, rf"{changes.FIREWALL}\{profile}"] = {"EnableFirewall": 0}

    def break_power_plan(self):
        self.registry[PC, condition.PLAN_KEY]["ActivePowerScheme"] = SAVER

    def break_windows_disk(self):
        self.free = 4 * 1024
        self.places |= {"temporary": 60 * 1024, "browser_chrome": 900, "recycle_bin": 70 * 1024}
        self.open = "browser_chrome"

    def break_startup(self, n: int = 12):
        self.registry[USER, RUN] = {f"Program {i:02}": "a.exe" for i in range(n - 2)}
        self.registry[PC, RUN] = {"For everyone": "b.exe"}
        self.registry[USER, rf"{startup.STORE}\Maker.Phone_abc\Task"] = {"State": 2}
        marks = rf"{startup.VERSION}\Explorer\StartupApproved\Run"
        self.registry[USER, marks] = {"Program 01": b"\2" + bytes(11)}
