"""The six layers of "No internet", from the network adapter to a web page.

Everything here only reads. The internet layers contact public test addresses (Cloudflare,
Google and Microsoft) and send them nothing about this PC.
"""

import ctypes
import http.client
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import replace
from ipaddress import IPv4Address
from queue import Empty, Queue

from cruzdiag import windows
from cruzdiag.model import PUBLIC_IPS, Check, Context, Skipped, Step

PINGS = 4
TEST_NAMES = ("www.msftconnecttest.com", "www.microsoft.com")
# Windows uses this same page to know if a network has internet.
PLAIN_PAGE = ("http://www.msftconnecttest.com/connecttest.txt", b"Microsoft Connect Test")
SECURE_PAGE = "https://www.microsoft.com/"
DNS_WAIT = 8.0
WEB_WAIT = 6.0

# Values of MSFT_NetAdapter, MSFT_NetIPAddress and MSFT_NetRoute.
ENABLED, CONNECTED, WIFI, CABLE, ACTIVE = 1, 1, 71, 6, 1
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
    """Adapters, addresses and default routes."""
    return windows.read(context, "network", QUERY, summarize)


def summarize(raw: dict) -> dict:
    """Keep only what the checks need. Raises TypeError if an address has no text."""
    for key in ("routes", "adapters", "addresses"):
        for row in windows.rows(raw, key):
            if type(row["InterfaceIndex"]) is not int:
                raise ValueError("Invalid interface index")
    for row in raw["addresses"]:
        if type(row["Store"]) is not int or type(row["AddressState"]) is not int:
            raise ValueError("Invalid address state")
    for row in raw["routes"]:
        if any(type(row[k]) is not int for k in ("Store", "RouteMetric", "InterfaceMetric")):
            raise ValueError("Invalid route")
    for adapter in raw["adapters"]:
        if type(adapter["ConnectorPresent"]) is not bool or any(
            type(adapter[key]) is not int
            for key in ("MediaConnectState", "InterfaceAdminStatus", "InterfaceType")
        ):
            raise ValueError("Invalid adapter")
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
        and (main is None or i["InterfaceIndex"] == main)
        and i["Store"] == ACTIVE
        and i["AddressState"] in (3, 4)  # Deprecated or preferred.
    ]
    for text in addresses + [r["NextHop"] for r in routes]:
        if not isinstance(text, str) or IPv4Address(text).is_multicast:
            raise ValueError("Invalid IPv4 address")
    addresses = [text for text in addresses if text != "0.0.0.0"]
    return {
        "adapters": len(adapters),
        "enabled": sum(a["InterfaceAdminStatus"] == ENABLED for a in adapters),
        "type": in_use[0]["InterfaceType"] if in_use else None,
        "addresses": addresses,
        "has_route": bool(routes),
        # A direct connection (some VPN and mobile modems) has no router address.
        "router": routes[0]["NextHop"] if routes and routes[0]["NextHop"] != "0.0.0.0" else None,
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
    command = [str(windows.SYSTEM / "ping.exe"), "-4", "-n", str(PINGS), "-w", "1000", address]
    output = context.run(command, timeout=12)
    return min(len(re.findall(r"\bTTL=\d+\b", output, re.I)), PINGS)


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
    if "router" not in by_name:
        return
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
    try:
        count = ping(context, PUBLIC_IPS[0])
    except Skipped:
        # TCP can confirm connectivity even if Windows could not launch ping.
        if not context.cancel.is_set() and any(connects(address) for address in PUBLIC_IPS):
            return Check("internet_ip", "tcp_connected", "ok")
        raise
    if count:
        return replies("internet_ip", count)
    # Some networks block ping, so a normal connection has the last word.
    if any(not context.cancel.is_set() and connects(address) for address in PUBLIC_IPS):
        return Check("internet_ip", "ping_blocked", "ok")
    return Check("internet_ip", "replies", "critical", {"n": 0, "total": PINGS})


def resolves(name: str) -> bool:
    """Ask Windows for a name without its cache or the hosts file (DnsQuery_W)."""
    type_a, options, record = 1, 0x8 | 0x40, ctypes.c_void_p()
    dns = windows.library("dnsapi.dll")
    dns.DnsFree.argtypes = (ctypes.c_void_p, ctypes.c_int)
    failed = dns.DnsQuery_W(
        ctypes.c_wchar_p(name), type_a, options, None, ctypes.byref(record), None
    )
    if record:
        dns.DnsFree(record, 1)
    return not failed


def together[T](
    calls: Sequence[Callable[[], T]],
    timeout: float,
    missing: T,
    cancel: threading.Event | None = None,
) -> list[T]:
    """A shared deadline also bounds the wait for Windows name resolution.

    Calls may outlive the deadline. They only write to their own queue and cannot hold
    the program open or change a returned result.
    """
    replies = Queue()

    def ask(index: int, call: Callable[[], T]) -> None:
        try:
            replies.put((index, call()))
        except Exception as error:
            replies.put((index, error))

    end = time.monotonic() + timeout
    for index, call in enumerate(calls):
        threading.Thread(target=ask, args=(index, call), daemon=True).start()
    answers = [missing] * len(calls)
    pending = len(calls)
    while pending and not (cancel and cancel.is_set()):
        left = end - time.monotonic()
        if left <= 0:
            break
        try:
            index, answer = replies.get(timeout=min(0.05, left) if cancel else left)
        except Empty:
            continue
        if isinstance(answer, Exception):
            raise answer
        answers[index] = answer
        pending -= 1
    return answers


def check_dns(context: Context) -> Check:
    calls = [lambda name=name: resolves(name) for name in TEST_NAMES]
    found = together(calls, DNS_WAIT, False, context.cancel)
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
        with urllib.request.build_opener(_NoRedirect).open(address, timeout=WEB_WAIT) as answer:
            return "ok" if answer.read(200).strip() == expected else "sign_in"
    except urllib.error.HTTPError as error:
        return "sign_in" if error.code < 400 or error.code == 511 else "failed"
    except (OSError, ValueError, http.client.HTTPException):  # Or it was not a web page.
        return "failed"


def open_secure_page() -> str:
    """ok, certificate or failed."""
    try:
        request = urllib.request.Request(SECURE_PAGE, method="HEAD")
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=WEB_WAIT):
            return "ok"
    except urllib.error.HTTPError as error:
        return "ok" if error.code < 500 else "failed"  # The site answered.
    except urllib.error.URLError as error:
        wrong = isinstance(error.reason, ssl.SSLCertVerificationError)
        return "certificate" if wrong else "failed"
    except (OSError, ValueError, http.client.HTTPException):
        return "failed"


def check_web(context: Context) -> Check:
    plain, secure = together(
        (open_plain_page, open_secure_page), WEB_WAIT + 1, "failed", context.cancel
    )
    if plain == "sign_in":
        return Check("web", "sign_in", "critical")
    if secure == "certificate":
        return Check("web", "certificate", "warning")
    count = (plain == "ok") + (secure == "ok")
    status = ("critical", "warning", "ok")[count]
    return Check("web", "pages_opened", status, {"n": count, "total": 2})


STEPS = (
    Step("adapter", check_adapter, seconds=2, limit=windows.LIMIT, layer=True),
    Step("local_ip", check_local_ip, seconds=0.2, limit=windows.LIMIT, layer=True),
    Step("router", check_router, seconds=3.5, limit=25, layer=True),
    Step("internet_ip", check_internet_ip, 3.5, limit=25, layer=True, after=settle_router),
    Step("dns", check_dns, seconds=0.5, limit=12, layer=True),
    Step("web", check_web, seconds=1, limit=25, layer=True),
)
