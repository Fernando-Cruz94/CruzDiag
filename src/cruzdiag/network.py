"""The six layers of "No internet", from the network adapter to a web page.

Everything here only reads. The internet layers contact public test addresses (Cloudflare,
Google and Microsoft) and send them nothing about this PC.
"""

import ctypes
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from cruzdiag.model import Check, Context, Skipped, Step

PINGS = 4
PUBLIC_IPS = ("1.1.1.1", "8.8.8.8")
TEST_NAMES = ("www.msftconnecttest.com", "www.microsoft.com")
# Windows uses this same page to know if a network has internet.
PLAIN_PAGE = ("http://www.msftconnecttest.com/connecttest.txt", b"Microsoft Connect Test")
SECURE_PAGE = "https://www.microsoft.com/"
DNS_WAIT = 8.0

SYSTEM = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
# Values of MSFT_NetAdapter, MSFT_NetIPAddress and MSFT_NetRoute.
ENABLED, CONNECTED, WIFI, CABLE, ACTIVE, DUPLICATE = 1, 1, 71, 6, 1, 2
QUERY = """
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$n = @{ Namespace = 'root/StandardCimv2' }
$a = Get-CimInstance @n MSFT_NetAdapter |
  Select-Object InterfaceIndex, ConnectorPresent, MediaConnectState, InterfaceAdminStatus,
    InterfaceType
$i = Get-CimInstance @n MSFT_NetIPAddress -Filter 'AddressFamily=2' |
  Select-Object InterfaceIndex, IPAddress, AddressState, Store
$r = Get-CimInstance @n MSFT_NetRoute -Filter "DestinationPrefix='0.0.0.0/0'" |
  Select-Object InterfaceIndex, NextHop, RouteMetric, InterfaceMetric, Store
@{ adapters = @($a); addresses = @($i); routes = @($r) } | ConvertTo-Json -Depth 3 -Compress
"""


def read_network(context: Context) -> dict:
    """Adapters, addresses and default routes. Windows is asked once per scan, even if it fails."""
    if "network" not in context.facts:
        try:
            context.facts["network"] = ask_windows(context)
        except Skipped as skipped:
            context.facts["network"] = skipped
    network = context.facts["network"]
    if isinstance(network, Skipped):
        raise Skipped(network.reason) from network
    return network


def ask_windows(context: Context) -> dict:
    powershell = SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    output = context.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-Command", QUERY], timeout=20
    )
    try:
        return summarize(json.loads(output))
    except (ValueError, KeyError, TypeError) as error:
        raise Skipped("windows_no_answer") from error


def summarize(raw: dict) -> dict:
    """Keep only what the checks need. Raises TypeError if an address has no text."""
    routes = [r for r in raw["routes"] if r["Store"] == ACTIVE]
    routed = {r["InterfaceIndex"] for r in routes}
    # Virtual adapters count only when the traffic goes out through them (VPN, Hyper-V).
    adapters = [
        a for a in raw["adapters"] if a["ConnectorPresent"] or a["InterfaceIndex"] in routed
    ]
    physical = {a["InterfaceIndex"] for a in adapters if a["ConnectorPresent"]}
    connected = {a["InterfaceIndex"] for a in adapters if a["MediaConnectState"] == CONNECTED}
    routes = sorted(
        (r for r in routes if r["InterfaceIndex"] in connected),
        key=lambda r: (
            r["InterfaceIndex"] not in physical,
            r["RouteMetric"] + r["InterfaceMetric"],
        ),
    )
    main = routes[0]["InterfaceIndex"] if routes else None
    in_use = sorted(
        (a for a in adapters if a["InterfaceIndex"] in connected),
        key=lambda a: a["InterfaceIndex"] != main,
    )
    addresses = [
        i["IPAddress"]
        for i in raw["addresses"]
        if i["InterfaceIndex"] in connected
        and i["Store"] == ACTIVE
        and i["AddressState"] != DUPLICATE
    ]
    if not all(isinstance(text, str) for text in addresses + [r["NextHop"] for r in routes]):
        raise TypeError("Windows gave an address without text")
    return {
        "adapters": len(adapters),
        "enabled": sum(a["InterfaceAdminStatus"] == ENABLED for a in adapters),
        "type": in_use[0]["InterfaceType"] if in_use else None,
        "addresses": addresses,
        "has_route": bool(routes),
        # A direct connection (some VPN and mobile modems) has no router address.
        "router": next((r["NextHop"] for r in routes if r["NextHop"] != "0.0.0.0"), None),
    }


def check_adapter(context: Context) -> Check:
    network = read_network(context)
    if not network["adapters"]:
        return Check("adapter", "no_adapter", "critical")
    if not network["enabled"]:
        return Check("adapter", "adapter_disabled", "critical")
    if network["type"] is None:
        return Check("adapter", "not_connected", "critical")
    data = {WIFI: "wifi_connected", CABLE: "cable_connected"}.get(network["type"], "connected")
    return Check("adapter", data, "ok")


def check_local_ip(context: Context) -> Check:
    addresses = read_network(context)["addresses"]
    if any(not address.startswith("169.254.") for address in addresses):
        return Check("local_ip", "assigned", "ok")
    # Windows gives itself a 169.254 address when the router does not give one.
    return Check("local_ip", "automatic_address" if addresses else "no_address", "critical")


def ping(context: Context, address: str) -> int:
    """Number of replies. Only a real reply has "TTL=", in every Windows language."""
    command = [str(SYSTEM / "ping.exe"), "-4", "-n", str(PINGS), "-w", "1000", address]
    return min(len(re.findall(r"TTL=", context.run(command, timeout=12), re.I)), PINGS)


def replies(name: str, count: int) -> Check:
    status = "ok" if count == PINGS else "warning"
    return Check(name, "replies", status, {"n": count, "total": PINGS})


def check_router(context: Context) -> Check:
    network = read_network(context)
    if not network["has_route"]:
        return Check("router", "no_router", "critical")
    if network["router"] is None:
        return Check("router", "direct_connection", "ok")
    # No replies is only a warning until the internet layer says if the router works.
    return replies("router", ping(context, network["router"]))


def settle_router(checks: list[Check]) -> None:
    """Some routers work but ignore ping, so blame it only if there is no way out."""
    by_name = {check.name: (index, check) for index, check in enumerate(checks)}
    index, router = by_name["router"]
    internet = by_name["internet_ip"][1]
    if router.data != "replies" or router.values["n"]:
        return
    if internet.status == "critical":
        checks[index] = replace(router, status="critical")
    elif internet.status in ("ok", "warning"):
        checks[index] = Check("router", "ping_ignored", "ok")


def connects(address: str) -> bool:
    try:
        with socket.create_connection((address, 443), timeout=3):
            return True
    except OSError:
        return False


def check_internet_ip(context: Context) -> Check:
    count = ping(context, PUBLIC_IPS[0])
    if count:
        return replies("internet_ip", count)
    # Some networks block ping, so a normal connection has the last word.
    if any(connects(address) for address in PUBLIC_IPS):
        return Check("internet_ip", "ping_blocked", "ok")
    return Check("internet_ip", "replies", "critical", {"n": 0, "total": PINGS})


def resolves(name: str) -> bool:
    """Ask Windows for a name without its cache or the hosts file (DnsQuery_W)."""
    type_a, options, record = 1, 0x8 | 0x40, ctypes.c_void_p()
    dns = ctypes.WinDLL("dnsapi")
    dns.DnsFree.argtypes = (ctypes.c_void_p, ctypes.c_int)
    failed = dns.DnsQuery_W(
        ctypes.c_wchar_p(name), type_a, options, None, ctypes.byref(record), None
    )
    if record:
        dns.DnsFree(record, 1)
    return not failed


def check_dns(context: Context) -> Check:
    found: list[bool] = []
    errors: list[Exception] = []

    def ask(name: str) -> None:
        try:
            found.append(resolves(name))
        except Exception as error:
            errors.append(error)

    # Windows can wait much longer for a server that is not there.
    threads = [threading.Thread(target=ask, args=(name,), daemon=True) for name in TEST_NAMES]
    for thread in threads:
        thread.start()
    end = time.monotonic() + DNS_WAIT
    while any(thread.is_alive() for thread in threads) and time.monotonic() < end:
        if context.cancel.wait(0.05):
            break
    if errors:  # An error of CruzDiag is not a DNS failure.
        raise errors[0]
    count, total = sum(found), len(TEST_NAMES)
    status = "ok" if count == total else "warning" if count else "critical"
    return Check("dns", "names_found", status, {"n": count, "total": total})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_plain_page() -> str:
    """ok, sign_in (another page answered, as in hotels and airports) or failed."""
    address, expected = PLAIN_PAGE
    try:
        with urllib.request.build_opener(_NoRedirect).open(address, timeout=6) as answer:
            return "ok" if answer.read(200).strip() == expected else "sign_in"
    except urllib.error.HTTPError as error:
        return "sign_in" if error.code < 400 or error.code == 511 else "failed"
    except (OSError, ValueError):
        return "failed"


def open_secure_page() -> str:
    """ok, certificate or failed."""
    try:
        request = urllib.request.Request(SECURE_PAGE, method="HEAD")
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=6):
            return "ok"
    except urllib.error.HTTPError as error:
        return "ok" if error.code < 500 else "failed"  # The site answered.
    except urllib.error.URLError as error:
        wrong = isinstance(error.reason, ssl.SSLCertVerificationError)
        return "certificate" if wrong else "failed"
    except (OSError, ValueError):
        return "failed"


def check_web(context: Context) -> Check:
    with ThreadPoolExecutor(2) as pool:
        plain, secure = pool.submit(open_plain_page), pool.submit(open_secure_page)
        plain, secure = plain.result(), secure.result()
    if plain == "sign_in":
        return Check("web", "sign_in", "critical")
    if secure == "certificate":
        return Check("web", "certificate", "warning")
    count = (plain == "ok") + (secure == "ok")
    status = ("critical", "warning", "ok")[count]
    return Check("web", "pages_opened", status, {"n": count, "total": 2})


STEPS = (
    Step("adapter", check_adapter, seconds=2, limit=25, layer=True),
    Step("local_ip", check_local_ip, seconds=0.2, limit=25, layer=True),
    Step("router", check_router, seconds=3.5, limit=25, layer=True),
    Step("internet_ip", check_internet_ip, 3.5, limit=25, layer=True, after=settle_router),
    Step("dns", check_dns, seconds=0.5, limit=12, layer=True),
    Step("web", check_web, seconds=1, limit=25, layer=True),
)
